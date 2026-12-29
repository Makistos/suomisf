# SuomiSF API Test Documentation

This document provides detailed descriptions of all API tests, including
what they test, their parameter values, and expected behaviors.

**Last Updated:** 2026-12-29

---

## Table of Contents

1. [Test File Overview](#test-file-overview)
2. [Test Infrastructure](#test-infrastructure)
   - [Test data (golden dump)](#test-data-golden-dump)
3. [Authentication Tests (test_auth.py)](#authentication-tests)
4. [Entity Tests (test_entities.py)](#entity-tests)
   - [Not Found Tests (test_not_found.py)](#not-found-tests)
5. [Filter & Search Tests (test_filters.py)](#filter--search-tests)
6. [Related Data Tests (test_related.py)](#related-data-tests)
7. [Statistics Tests (test_stats.py)](#statistics-tests)
8. [Miscellaneous Tests (test_misc.py)](#miscellaneous-tests)
9. [Works CRUD Tests (test_works.py)](#works-crud-tests)
10. [Editions CRUD Tests (test_editions.py)](#editions-crud-tests)
11. [Work Shorts Tests (test_work_shorts.py)](#work-shorts-tests)
12. [Edition Shorts Tests (test_edition_shorts.py)](#edition-shorts-tests)
13. [Person Shorts Tests (test_person_shorts.py)](#person-shorts-tests)
14. [Person Tests (test_persons.py)](#person-tests)
15. [Short Story Tests (test_shorts.py)](#short-story-tests)
16. [Award Tests (test_awards.py)](#award-tests)
    - [Award Import Tests (test_award_import_preview.py, test_award_import_wikipedia.py)](#award-import-tests)
17. [Tag Tests (test_tags.py)](#tag-tests)
18. [Work Extra Tests (test_works_extra.py)](#work-extra-tests)
19. [Edition Extra Tests (test_editions_extra.py)](#edition-extra-tests)
20. [Magazine & Issue Tests (test_magazines_issues.py)](#magazine--issue-tests)
21. [Publisher & Series Tests (test_series_publishers.py)](#publisher--series-tests)
22. [User Tests (test_users.py)](#user-tests)
23. [Edition Contributor Tests (test_edition_contributors.py)](#edition-contributor-tests)
24. [Work Contributor Tests (test_work_contributors.py)](#work-contributor-tests)
25. [Edition Work Link Tests (test_edition_work_link.py)](#edition-work-link-tests)
26. [Kirjasampo Tag Fetch Tests (test_kirjasampo.py)](#kirjasampo-tag-fetch-tests)
    - [Kirjasampo Check Tests (test_kirjasampo_check.py)](#kirjasampo-check-tests)
27. [Change Log Tests (test_change_log.py)](#change-log-tests)
28. [Work Similarity Tests (test_work_similarity.py)](#work-similarity-tests)
29. [Similar Works API Tests (test_work_similarity_api.py)](#similar-works-api-tests)
30. [Work Cover Tests (test_work_cover.py)](#work-cover-tests)
31. [Book Index Tests (test_bookindex.py)](#book-index-tests)
32. [Publisher Index Tests (test_publisherindex.py)](#publisher-index-tests)
33. [Publisher Page Tests (test_publisherpage.py)](#publisher-page-tests)
34. [Tag Index Tests (test_tagindex.py)](#tag-index-tests)
35. [Contributor Saves (test_editor_saves.py)](#contributor-saves-test_editor_savespy)
36. [Route Inventory Tests (test_route_inventory.py)](#route-inventory-tests)
    - [Route Support Tests (test_route_support.py)](#route-support-tests)
37. [Lint Baseline Tests (test_lint_baseline.py)](#lint-baseline-tests)
38. [Code Rule Tests (test_code_rules.py)](#code-rule-tests)
39. [HTTP Contract Tests (test_http_contract.py)](#http-contract-tests)
40. [Network Guard Tests (test_netguard.py)](#network-guard-tests)
41. [Article Tests (test_articles.py)](#article-tests)
42. [Pricing Route Tests (test_pricing_api.py)](#pricing-route-tests)
43. [Untested Branch Tests (test_untested_branches.py)](#untested-branch-tests)
44. [Token Support Tests (test_support_tokens.py)](#token-support-tests)
45. [Session Fixture Tests (test_db_session.py)](#session-fixture-tests)
46. [Identity Tests (test_identity.py)](#identity-tests)
47. [Feedback Sender Address Tests (test_feedback.py)](#feedback-sender-address-tests)

---

## Test File Overview

| File | Purpose | Test Count |
|------|---------|------------|
| test_auth.py | Authentication & authorization | 28 |
| test_entities.py | Entity CRUD read operations | 42 |
| test_not_found.py | Missing records (404) of every entity, malformed ids (400) | 21 |
| test_filters.py | Filter & search endpoints | 29 |
| test_related.py | Related/nested data endpoints | 8 |
| test_stats.py | Statistics endpoints | 44 |
| test_misc.py | Miscellaneous endpoints | 12 |
| test_works.py | Work lifecycle CRUD | 7 |
| test_editions.py | Edition lifecycle CRUD | 6 |
| test_work_shorts.py | Work shorts (omnibus) endpoint | 4 |
| test_edition_shorts.py | Edition-short relationships | 10 |
| test_person_shorts.py | Person-short relationships | 8 |
| test_persons.py | Person endpoints (CRUD, related) | 14 |
| test_shorts.py | Short story endpoints (types, CRUD, related) | 28 |
| test_awards.py | Award endpoints (types, categories, filter, list counts) | 36 |
| api/test_award_import_preview.py | Award import end to end: migration 067, preview, save | 3 |
| api/test_award_import_wikipedia.py | Wikipedia award page parsers (no network, no database) | 18 |
| test_tags.py | Tag endpoints (quick, types, form, merge) | 16 |
| test_works_extra.py | Work endpoints (omnibus, tags, incomplete, shorts save) | 32 |
| test_editions_extra.py | Edition endpoints (changes, owners, wishlist, images) | 34 |
| test_magazines_issues.py | Magazine & Issue endpoints (CRUD, tags, contributors, current editor, named neighbours, issue delete, the two stub routes) | 40 |
| api/test_issue_fields.py | Each plain field of an issue: created, changed, emptied, wrong value, change log | 21 |
| api/test_person_fields.py | Each plain field of a person: created, changed, emptied, wrong value, change log | 24 |
| test_impl_helpers.py | `apply_fields`, the shared setter of plain fields: new object, changed fields, empty text, zero | 5 |
| test_series_publishers.py | Publisher, PubSeries, BookSeries endpoints | 27 |
| test_users.py | User endpoints (list, get, stats/genres, stats/read-genres) | 14 |
| api/test_auth_user_data.py | Admin-only writes, users' own data, no email addresses in public answers | 34 |
| test_startup_secrets.py | Production does not start without its secret keys | 7 |
| test_edition_contributors.py | EditionContributor CRUD, migration integrity | 10 |
| test_work_contributors.py | WorkContributor CRUD, migration integrity | 9 |
| test_edition_work_link.py | Edition.work_id direct FK (Migration 004) | 10 |
| test_people_aliases.py | Person alias linking, work merge, filter endpoint | 4 |
| test_work_similarity.py | Similar works job (scripts/work_similarity.py) | 34 |
| api/test_work_similarity_api.py | GET /api/works/{id}/similar | 6 |
| api/test_work_cover.py | PUT /api/works/{id}/cover, `cover_image_id` | 7 |
| api/test_bookindex.py | GET /api/bookindex (paging, filters, sorting, own marks, tag) and /api/bookindex/stats | 33 |
| api/test_publisherindex.py | GET /api/publisherindex (counts, years, magazines, order) | 5 |
| api/test_tagindex.py | GET /api/tagindex (groups, letters, search, sort, unused tags, book series) | 10 |
| api/test_peopleindex.py | GET /api/peopleindex (paging, counts per role, filters, sorts) | 10 |
| api/test_pubseriespage.py | GET /api/pubseriesindex, /api/pubseries/:id/summary and /editions | 8 |
| api/test_bookseriespage.py | GET /api/bookseriesindex, /api/bookseries/:id/summary (with its tags), the book index's series filter and orders | 10 |
| api/test_bookseries_tags.py | Tags on book series: save, validation, PUT/DELETE /api/bookseries/:id/tags/:tagid, log, tag page, counts, merge, delete | 18 |
| api/test_shortindex.py | GET /api/shortindex (paging, payload, person and role, filters, sorts) | 9 |
| api/test_userbooks.py | GET /api/users/:id/books (the three lists, paging, search, filters, sorts) | 6 |
| api/test_latestfeed.py | Latest additions (sort=added, GET /api/latesteditions) and GET /api/changefeed | 7 |
| api/test_searchhits.py | GET /api/searchhits (the same hits as search_with_fts, counts, facts) and issue titles | 7 |
| api/test_search.py | GET /api/searchhits titles-only: a person found by alt_name and other_names | 3 |
| api/test_suggestions.py | POST /api/searchworks: the facets' total and random suggestions with exclude | 4 |
| api/test_publisherpage.py | GET /api/publishers/:id/summary and /editions (facts, series, magazines, genres, paging, filters, sorts, own marks and counts, first editions, genre) | 17 |
| api/test_route_inventory.py | The served routes against the frozen inventory (`fixtures/contract/routes.json`): same routes, same protection, 403 for a user on every admin route, 404 for text where a path wants a number | 161 |
| api/test_http_contract.py | What the frontend relies on outside any one route: CORS, the answers to a missing or bad token, the tokens, path matching, static files, request bodies | 54 |
| test_rawpath.py | `tests/support/rawpath.py`: a path reaches the application as it is written (no database) | 5 |
| test_route_support.py | `tests/support/routes.py` itself: path forms, the auth kind of a handler, matching, the inventory's file format (no database) | 30 |
| test_lint_baseline.py | ruff findings against the recorded counts (`fixtures/contract/ruff_baseline.json`): no new ones | 6 |
| test_code_rules.py | Type hints on every function of the code the FastAPI migration adds; nothing but `app/__init__.py` imports a route module | 9 |
| test_netguard.py | `tests/support/netguard.py` and `stubs.py`: nothing but this machine is reached, a test that tries fails (no database) | 33 |
| api/test_articles.py | GET /api/articles/{id} and its tags, PUT and DELETE of a tag | 13 |
| api/test_pricing_api.py | The pricing routes over HTTP with the shops' recorded pages: search, fetch, save, count, price sources, scrape-url | 24 |
| api/test_person_images.py | POST /api/person/{id}/images, and GET (Wikimedia candidates, search stubbed) | 10 |
| api/test_untested_branches.py | Branches of 36 views that no test ran: text where an id belongs, a filter pattern of one letter, a body that is no JSON, requests that end in an unhandled exception | 78 |
| test_support_tokens.py | `tests/support/tokens.py`: a token minted with PyJWT is one the application takes for its own | 10 |
| test_db_session.py | The `db_session` fixture: a plain session on the test database, nothing uncommitted left behind | 2 |
| test_identity.py | `app/identity.py`: nobody is making the request when there is no request | 1 |
| api/test_feedback.py | Palaute, messages to the admins: sending, the send limit and the sender's address, pictures, replies, the admin routes, Discord (only the sender's address is described below so far) | 61 |
| api/test_change_log.py | Every change leaves a row in the change log saying who changed what and when; deleting a change; the work change history | 30 |

---

## Test Infrastructure

### Configuration Files

- **conftest.py**: Pytest fixtures and configuration
  - `setup_test_database`: Auto-recreates test DB, creates
    users, and updates snapshots (session-scoped, autouse)
  - `_apply_migration_001()`: Applies
    `migrations/001_shortstory_migration.sql` to the test DB
    after cloning (creates `editionshortstory` and
    `storycontributor` tables, populates from Part data)
  - `_apply_migration_002()`: Applies
    `migrations/002_edition_contributor_migration.sql` to the
    test DB after cloning (creates `editioncontributor` table,
    populates from Contributor+Part data for roles 2,3,4,5,7)
  - `_apply_migration_003()`: Applies
    `migrations/003_work_contributor_migration.sql` to the
    test DB after cloning (creates `workcontributor` table,
    populates from Contributor+Part data for roles 1,3,6)
  - `_apply_migration_004()`: Applies
    `migrations/004_edition_work_direct_link.sql` to the
    test DB after cloning (adds `edition.work_id` column,
    populates from Part rows with shortstory_id IS NULL)
  - `_apply_migration_053()`: Applies
    `migrations/053_work_cover_image.sql` (adds `work.cover_image_id`)
    until the golden dump is refreshed from a database that has it
  - `app` fixture: Patches `route_helpers.db_url` and
    `orm_decl.db_url` to use the test DB URL, and replaces
    Flask-SQLAlchemy's cached engine. conftest.py sets
    `SUOMISF_DOTENV=.env.e2e` at module load, so
    `app/__init__.py`'s `load_dotenv(SUOMISF_DOTENV, override=True)`
    call lands on `.env.e2e` (pointing at `suomisf_test`) instead of
    falling back to production's `.env` - this also has to happen
    before `create_test_users()` runs, since that's what triggers the
    first import of `app` in the pytest process.
  - `api_client`: Flask test client wrapper with auth support
  - `snapshot_manager`: Manages snapshot comparisons. `tags` lists are
    compared sorted by id (`snapshot_helpers.sort_tag_lists`): they come
    from an unordered relationship, so their order varies between runs.
    Unit tests: `test_snapshot_compare.py`.
  - `app`, `client`: Flask app fixtures
  - `db_session`: a plain SQLAlchemy session on the test database
    (`new_session()`), new for each test and closed after it, so what
    the test did not commit is rolled back. No application context
    is involved. Tests that only read open their own with
    `with new_session() as session:`.
  - `create_test_users()`: adds Test User and Test Admin through a
    plain session
  - `pytest_plugins`: loads `tests.support.netguard` (the network
    guard, see **support/** below) and pytest's own `pytester`,
    which `test_netguard.py` uses to run small pytest sessions

- **pytest.ini**: `addopts` has `-m "not network"`: a plain run
  leaves the tests marked `network` out; `-m network` on the
  command line runs them. pytest reads this file for any path
  under `tests/`. A bare `pytest` in the repo root reads
  `pyproject.toml` instead; there the guard skips the marked tests

- **test_parameters.json**: Parameterized test data
  - Contains entity IDs from the database
  - Defines filter patterns and search queries
  - Includes notes describing each test case

- **base_test.py**: Base test class with assertion helpers
  - `assert_response_format()`: Validates API response structure
  - `assert_list_response()`: Validates list responses
  - `assert_dict_response()`: Validates dict responses

- **support/**: helpers of the tests that guard the FastAPI migration
  (`docs/superpowers/plans/2026-12-28-fastapi-migration.md`)
  - `routes.py`: `served_routes()` lists what the application serves
    as `RouteInfo` (`methods`, `path`, `auth`, `module`, `view`). Paths
    have one form for Flask and FastAPI (`<int:x>` is `{x:int}`, `<x>`
    is `{x}`); HEAD, OPTIONS and the static route are left out. The
    auth kind is read from the handler's decorators and body.
    `frozen_routes()` reads the recorded list, `fill_path()` puts
    values into a path, `routes_matching()` tells which patterns a
    path fits.
  - `lint.py`: `ruff_counts()` (findings per file and rule),
    `new_findings()` and `fixed_findings()` against a baseline.
  - `rawpath.py`: `get_raw(client, path)` sends a GET with the path
    as it is written. A test client reads `//static/x` as a host
    called `static` and tidies `/static/../x` away; a server passes
    both on.
  - `netguard.py`: a pytest plugin (`pytest_plugins` in conftest.py
    loads it) that keeps the suite on this machine. It stands in
    front of `socket.socket.connect`, `connect_ex` and
    `socket.getaddrinfo`: loopback addresses, `localhost` and unix
    sockets pass, anything else is refused with `NetworkRefused` (an
    `OSError`) and recorded. The autouse fixture `_no_network` then
    fails the test during which it happened ("refused network
    use: ...", reported as an error at teardown), because handlers
    catch exceptions. For a test marked `network` the guard is off;
    such a test runs only when `-m` names the marker, and is skipped
    otherwise (`pytest_collection_modifyitems`), also when pytest
    reads another config file than `tests/pytest.ini`.
    `SUOMISF_NETGUARD=record` refuses and records but fails no test,
    and lists the attempts at the end of the run. The database
    driver connects below Python's socket module and is not
    affected.
  - `stubs.py`: stubs for calls that leave the machine, usable
    whichever framework serves the route.
    `replay_recorded_pages(monkeypatch)` makes `requests.get` of
    `app.impl_pricing` and `app.impl_award_import` answer from the
    pages in `fixtures/html` (recorded by
    `scripts/record_scraper_pages.py`); a request that was not
    recorded fails the test, and the returned dict maps a URL to
    bytes that replace its page. `recorded_index()` is the
    `index.json` of those pages (`pages`, `query`, `product_urls`).
    `patch_in_route_modules(monkeypatch, module, name, value)` sets
    a name in `app.api_<module>` and in `app.web.routers.<module>`,
    whichever exist: for a name a route module binds at import,
    such as `find_person_images`. `test_scrapers.py`,
    `test_pricing_api.py` and `test_person_images.py` use them.
  - `tokens.py`: tokens made without the web framework.
    `mint_token(identity, *, kind='access', expires_delta=None,
    claims=None)` writes with PyJWT what Flask-JWT-Extended writes
    for the application (`fresh`, `iat`, `jti`, `type`, `sub`, `nbf`,
    `csrf`, `exp`; HS256), signed with the application's key. The
    lifetime is the application's (15 minutes, 30 days for
    `kind='refresh'`) unless `expires_delta` is given; a negative one
    makes an expired token. `claims` adds claims or replaces those
    written. `app_claims(name, *, admin=False)` is what `/api/login`
    adds for a user (`is_administrator`, `role`, `name`). The
    expired-token tests of `test_bookindex.py`,
    `test_publisherpage.py` and `test_http_contract.py` use it.

- **fixtures/contract/**: what the migration must leave as it is
  - `routes.json`: the 280 routes with their auth kind. Compare with
    `pdm run python tests/scripts/route_inventory.py` (exit code 1 on
    a difference); `--write` records a route that was added or removed,
    or whose protection changed, on purpose.
  - `ruff_baseline.json`: ruff findings per file and rule (638). It
    only shrinks: `pdm run python tests/scripts/lint_baseline.py`
    compares, `--write` records fewer findings and refuses when a
    count has risen.

### Test Credentials

```python
TEST_ADMIN_NAME = 'Test Admin'
TEST_ADMIN_PASSWORD = 'testadminpass123'
```

---

## Test data (golden dump)

Tests (pytest and the frontend Playwright suite) restore `suomisf_test`
from a pinned dump, never from the live dev database. Refreshing the dev
database from production therefore cannot break them.

- **Where:** `~/.local/share/suomisf/golden.dump` (override with
  `SUOMISF_GOLDEN_DUMP`), mode 0600 in a 0700 folder. It stays outside
  the repo because it holds real user data (emails, password hashes)
  and the repo is public. A missing dump fails the run with the command
  to create it; there is no fallback to the live database.
- **Code:** `tests/scripts/golden.py`; unit tests in
  `tests/test_golden.py` (no database: run with `--skip-db-setup`).

### After updating the dev database from production

1. `pdm run golden-refresh`: dumps the dev database to a candidate,
   restores it into `suomisf_test`, generates candidate snapshots, runs
   the whole suite against them and prints a report. Each snapshot is:
   - `unchanged` or `data`: routine;
   - `structure`: a key appeared or disappeared in the API response. A
     code regression, or a migration that is in production but not in
     the code. Fix the code, then refresh again;
   - `added` / `removed`: the snapshot list changed;
   - `error`: the endpoint failed or returned non-200 on the candidate
     data. A regression: fix it before accepting.

   Tests listed as failing depend on hard-coded data (snapshot tests
   pass by construction, because they read the candidate's own
   snapshots). Make them data-independent, e.g. compare with the page's
   own reported total, and rerun one with the command the report
   prints: `SUOMISF_GOLDEN_DUMP=<candidate>
   SUOMISF_SNAPSHOTS_DIR=<candidate-snapshots> pdm run pytest <id>`.
2. Optional: in suomisf-ui,
   `SUOMISF_GOLDEN_DUMP=<candidate> npm run test:e2e`.
3. `pdm run golden-accept`: adopts the candidate, keeps the old dump as
   `golden.previous.dump` and updates `tests/fixtures/snapshots`. It
   refuses while there are structure changes, errors or failing tests
   (`--force` overrides), and when the candidate dump is not the one
   the report was made for (an interrupted refresh).
4. Run the tests and E2E, then commit `tests/fixtures/snapshots`.

**Rollback:**
`mv ~/.local/share/suomisf/golden.previous.dump
~/.local/share/suomisf/golden.dump && git checkout tests/fixtures/snapshots`

---

## Authentication Tests

**File:** `tests/api/test_auth.py`

### TestAuthentication

Tests for login endpoint behavior.

| Test | Endpoint | Description |
|------|----------|-------------|
| `test_login_with_valid_credentials` | POST /api/login | Verifies login returns token for valid email/password |
| `test_login_with_invalid_credentials` | POST /api/login | Verifies 401 for wrong credentials |
| `test_login_missing_fields` | POST /api/login | Verifies error for missing email/password |

### Write routes without a token

| Test | Input | Assertions |
|------|-------|------------|
| `test_write_route_without_token_is_401` | every POST, PUT, DELETE and PATCH of every route in `fixtures/contract/routes.json` (108 cases), path parameters filled with 1, no token. Left out: login and `PUBLIC_WRITE_ROUTES` of `test_route_auth.py` | 401 |

The cases come from `frozen_routes()` (`tests/support/routes.py`), not
from the framework's own route map, so they are the same on Flask and
on FastAPI. `test_route_inventory.py` keeps that list equal to what is
served, so a new write route is covered once it is recorded.

## Registration & Password Reset Tests

**File:** `tests/api/test_password_reset.py`

Uses the default `log` mail backend, so no real email is sent; reset
tokens are generated in-process with the same signed serializer the
endpoint uses. Temporary users are created with unique names and deleted
after each test.

### TestRegistrationEmail

| Test | Endpoint | Description |
|------|----------|-------------|
| `test_register_with_email_stores_it` | POST /api/register | Email is accepted and stored on the user |
| `test_register_without_email_still_works` | POST /api/register | Registration without email still succeeds (email NULL) |
| `test_register_duplicate_email_rejected` | POST /api/register | Second registration with the same email returns 401 |

### TestPasswordLength

One rule for registration and reset: 8 to 128 characters
(`PASSWORD_MIN_LENGTH` / `PASSWORD_MAX_LENGTH` in `app/impl_users.py`).

| Test | Endpoint | Description |
|------|----------|-------------|
| `test_register_seven_chars_rejected` | POST /api/register | `pw12345` returns 400 with "vähintään 8"; no user created |
| `test_register_empty_password_rejected` | POST /api/register | Empty password returns 401 (rejected by `login_options`); no user created |
| `test_register_129_chars_rejected` | POST /api/register | 129 chars returns 400 with "enintään 128"; no user created |
| `test_register_boundaries_accepted` | POST /api/register | 8 and 128 chars return 200 |

### TestPasswordReset

| Test | Endpoint | Description |
|------|----------|-------------|
| `test_forgot_unknown_email_returns_200` | POST /api/password/forgot | Unknown address returns 200 (no account enumeration) |
| `test_forgot_known_email_returns_200` | POST /api/password/forgot | Known address returns 200 |
| `test_reset_with_valid_token_changes_password` | POST /api/password/reset | Valid token sets new password; old password stops working |
| `test_reset_token_is_single_use` | POST /api/password/reset | Reusing a token after a successful reset returns 400 |
| `test_reset_invalid_token` | POST /api/password/reset | Malformed token returns 400 |
| `test_reset_seven_chars_rejected` | POST /api/password/reset | `pw12345` returns 400 with "vähintään 8" |
| `test_reset_129_chars_rejected` | POST /api/password/reset | 129 chars returns 400 with "enintään 128" |
| `test_reset_short_password_rejected` | POST /api/password/reset | `123` returns 400 |

### TestCollectionRequiresAuth

| Test | Endpoint | Description |
|------|----------|-------------|
| `test_get_collection_requires_auth` | GET /api/collection | Collection requires auth |
| `test_add_to_collection_requires_auth` | POST /api/editions/owner | Adding to collection requires auth |

---

## Entity Tests

**File:** `tests/api/test_entities.py`

Parameterized tests using IDs from `test_parameters.json`.

### TestWorks

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_work_returns_200` | id: 1, 4471, 4668, 67 | GET /api/works/{id} returns 200 |
| `test_get_work_has_required_fields` | id: 1, 4471, 4668, 67 | Response has id field |
| `test_get_work_matches_snapshot` | id: 1 | Compares against stored snapshot |

**Parameter Details:**
- id=1: First work in database
- id=4471: "Itse jumalat" (awarded work)
- id=4668: "Kuvitettu mies" (collection)
- id=67: "Ilmojen valloittaja" (multiple editions)

### TestEditions

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_edition_returns_200` | id: 1, 6734 | GET /api/editions/{id} returns 200 |
| `test_get_edition_has_required_fields` | id: 1, 6734 | Response has id field |
| `test_get_edition_matches_snapshot` | id: 1 | Compares against stored snapshot |

**Parameter Details:**
- id=1: First edition, single edition for work
- id=6734: "Hobitti", 2nd edition 14th printing

### TestPeople

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_person_returns_200` | id: 1, 2820, 1826 | GET /api/people/{id} returns 200 |
| `test_get_person_has_required_fields` | id: 1, 2820, 1826 | Response has id field |
| `test_get_person_matches_snapshot` | id: 1 | Compares against stored snapshot |

**Parameter Details:**
- id=1: Barry Unsworth (first person)
- id=2820: Ray Bradbury (prolific, awarded)
- id=1826: Jyrki Ijäs (editor, short stories, award)

### TestShorts

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_short_returns_200` | id: 1, 3561, 1009, 8596, 644 | Returns 200 |
| `test_get_short_has_required_fields` | id: 1, 3561, 1009, 8596, 644 | Has id field |
| `test_get_short_matches_snapshot` | id: 1 | Compares snapshot |

**Parameter Details:**
- id=1: First short story
- id=3561: Verronen "Bansheen kutsu"
- id=1009: Le Guin "Jäljittäjä" (awarded)
- id=8596: Länsikunnas "Profetioita maan alta" (genre)
- id=644: Howard "Kummittelevat pylväät" (poem)

### TestMagazines

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_magazine_returns_200` | id: 12, 30 | Returns 200 |
| `test_get_magazine_has_required_fields` | id: 12, 30 | Has id field |
| `test_get_magazines_list_matches_snapshot` | - | List matches snapshot |

**Parameter Details:**
- id=12: Finncon-lehti (no issues)
- id=30: Legolas

### TestIssues

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_issue_returns_200` | id: 75 | Returns 200 |
| `test_get_issue_has_required_fields` | id: 75 | Has id field |

**Parameter Details:**
- id=75: Alienisti 1/2008

### TestAwards

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_award_returns_200` | id: 1, 2, 16 | Returns 200 |
| `test_get_award_has_required_fields` | id: 1, 2, 16 | Has id field |
| `test_get_awards_list_matches_snapshot` | - | List matches snapshot |

**Parameter Details:**
- id=1: Damon Knight (personal award)
- id=2: Hugo
- id=16: Portin novellikilpailu

### TestTags

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_tag_returns_200` | id: 554, 1040, 1995, 1347, 1631, 2388 | Returns 200 |
| `test_get_tag_has_required_fields` | Same IDs | Has id field |
| `test_get_tags_list_matches_snapshot` | - | List matches snapshot |

**Parameter Details:**
- id=554: "miekka ja magia"
- id=1040: "filosofinen"
- id=1995: "kuningaskunnat"
- id=1347: "keski-ikäiset"
- id=1631: "1950-luku"
- id=2388: "korvat"

### TestPublishers

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_publisher_returns_200` | id: 150, 446 | Returns 200 |
| `test_get_publisher_has_required_fields` | id: 150, 446 | Has id field |
| `test_get_publishers_list_matches_snapshot` | - | List matches snapshot |

**Parameter Details:**
- id=150: Kirjayhtymä (large publisher)
- id=446: Hertta-kustannus (small publisher)

### TestBookSeries

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_bookseries_returns_200` | id: 410, 519 | Returns 200 |
| `test_get_bookseries_has_required_fields` | id: 410, 519 | Has id field |
| `test_get_bookseries_list_matches_snapshot` | - | List matches snapshot |

**Parameter Details:**
- id=410: Tarzan (many books, one author)
- id=519: Hitchhiker's Guide (multiple authors)

### TestPubSeries

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_pubseries_returns_200` | id: 1, 33 | Returns 200 |
| `test_get_pubseries_has_required_fields` | id: 1, 33 | Has id field |
| `test_get_pubseries_list_matches_snapshot` | - | List matches snapshot |

**Parameter Details:**
- id=1: "10mk:n romaaneja"
- id=33: "GALAXY Scifi"

---

## Not Found Tests

**File:** `tests/api/test_not_found.py`

The answer for a record that doesn't exist, for every entity in one place
(the entities' own files don't repeat it), and for a malformed id of three.

| Test | Parameters | Assertions |
|------|------------|------------|
| `test_get_missing_record_returns_404` | id 999999999 of awards, bookseries, editions, issues, magazines, people, publishers, pubseries, shorts, tags, tags/form, users, works | 404 with a `msg` |
| `test_get_malformed_id_returns_400` | id `abc` of people, tags, users | 400 |
| `test_delete_missing_record_returns_404` | as admin, id 999999999 of bookseries, editions, people, shorts, tags | 404 |

---

## Filter & Search Tests

**File:** `tests/api/test_filters.py`

### TestFilterPeople

| Test | Parameters | Description |
|------|------------|-------------|
| `test_filter_people_returns_200` | "Asi", "Lem" | Returns 200 |
| `test_filter_people_returns_list` | "Asi", "Lem" | Returns list |
| `test_filter_people_pattern_too_short` | "a" | Returns 400 (min 2 chars) |

**Parameter Details:**
- "Asi": Matches Asimov
- "Lem": Matches Lem

### TestFilterTags

| Test | Parameters | Description |
|------|------------|-------------|
| `test_filter_tags_returns_200` | "sci", "fan", "1900" | Returns 200 |
| `test_filter_tags_returns_list` | "sci", "fan", "1900" | Returns list |

**Parameter Details:**
- "sci": Science fiction
- "fan": Fantasia
- "1900": 1900-luku

### TestFilterPublishers

| Test | Parameters | Description |
|------|------------|-------------|
| `test_filter_publishers_returns_200` | "Tam", "WSO", "Ääres" | Returns 200 |
| `test_filter_publishers_returns_list` | Same | Returns list |
| `test_filter_publishers_pattern_too_short` | "a" | Returns 400 |

**Parameter Details:**
- "Tam": Tammi
- "WSO": WSOY
- "Ääres": Ääres (tests UTF-8)

### TestFilterBookSeries

| Test | Parameters | Description |
|------|------------|-------------|
| `test_filter_bookseries_returns_200` | "5. " | Returns 200 |
| `test_filter_bookseries_returns_list` | "5. " | Returns list |

**Parameter Details:**
- "5. ": Matches "5. aalto"

### TestFilterPubSeries

| Test | Parameters | Description |
|------|------------|-------------|
| `test_filter_pubseries_returns_200` | "10" | Returns 200 |
| `test_filter_pubseries_returns_list` | "10" | Returns list |

**Parameter Details:**
- "10": Matches two "10mk" series

### TestSearchWorks (POST)

| Test | Parameters | Description |
|------|------------|-------------|
| `test_searchworks_returns_200` | title, author, year | Returns 200 |
| `test_searchworks_returns_list` | Same | Returns list |

**Parameter Details:**
- `{"title": "Dyyni"}`: Search by title
- `{"author": "Asimov"}`: Search by author
- `{"year": 2000}`: Search by year

---

## Related Data Tests

**File:** `tests/api/test_related.py`

### TestWorksByAuthor

| Test | Parameters | Description |
|------|------------|-------------|
| `test_worksbyauthor_returns_200` | 2687, 3016 | Returns 200 |
| `test_worksbyauthor_returns_list` | Same | Returns list |

**Parameter Details:**
- 2687: Isaac Asimov
- 3016: E.T.A Hoffmann

### TestWorkAwards

| Test | Parameters | Description |
|------|------------|-------------|
| `test_work_awards_returns_200` | 1125 | Returns 200 |
| `test_work_awards_returns_list` | 1125 | Returns list |

**Parameter Details:**
- 1125: "Ennen päivänlaskua ei voi" (awarded)

### TestPersonShorts

| Test | Parameters | Description |
|------|------------|-------------|
| `test_person_shorts_returns_200` | 730 | Returns 200 |
| `test_person_shorts_returns_list` | 730 | Returns list |

**Parameter Details:**
- 730: Robert Silverberg

### TestPersonAwarded

| Test | Parameters | Description |
|------|------------|-------------|
| `test_person_awarded_returns_200` | 1943 | Returns 200 |
| `test_person_awarded_returns_list` | 1943 | Returns list |

**Parameter Details:**
- 1943: Robert Heinlein

### TestEditionShorts

| Test | Parameters | Description |
|------|------------|-------------|
| `test_edition_shorts_returns_200` | 4558 | Returns 200 |
| `test_edition_shorts_returns_list` | 4558 | Returns list |

**Parameter Details:**
- 4558: "Maameren tarinoita" (anthology)

### TestIssueShorts

| Test | Parameters | Description |
|------|------------|-------------|
| `test_issue_shorts_returns_200` | 92 | Returns 200 |
| `test_issue_shorts_returns_list` | 92 | Returns list |

**Parameter Details:**
- 92: Alienisti 1/2017

### TestIssueArticles

| Test | Parameters | Description |
|------|------------|-------------|
| `test_issue_articles_returns_200` | 27 | Returns 200 |
| `test_issue_articles_returns_list` | 27 | Returns list |

**Parameter Details:**
- 27: Aikakone 3/1988

---

## Statistics Tests

**File:** `tests/api/test_stats.py`

All stats endpoints return data and are compared against snapshots.

| Test Class | Endpoint | Tests |
|------------|----------|-------|
| TestGenreCounts | /api/stats/genrecounts | 200, has data, snapshot |
| TestPersonCounts | /api/stats/personcounts | 200, list, snapshot |
| TestStoryPersonCounts | /api/stats/storypersoncounts | 200, snapshot |
| TestPublisherCounts | /api/stats/publishercounts | 200, list, snapshot |
| TestWorksByYear | /api/stats/worksbyyear | 200, list, fields, snapshot |
| TestOrigWorksByYear | /api/stats/origworksbyyear | 200, snapshot |
| TestStoriesByYear | /api/stats/storiesbyyear | 200, snapshot |
| TestIssuesPerYear | /api/stats/issuesperyear | 200, snapshot |
| TestNationalityCounts | /api/stats/nationalitycounts | 200, list, snapshot |
| TestStoryNationalityCounts | /api/stats/storynationalitycounts | 200, snapshot |
| TestFilterStories | GET /api/stats/filterstories | no params, by type, year range, combined |
| TestStoryPersonCountsByType | GET /api/stats/storypersoncounts | type filter (novelli, artikkeli, invalid) |
| TestStoriesByYearTypes | GET /api/stats/storiesbyyear | type fields, multiple types, valid names |
| TestFilterWorks | POST /api/stats/filterworks | empty filter |
| TestMiscStats | /api/stats/misc | 200, has data, snapshot |

---

## Miscellaneous Tests

**File:** `tests/api/test_misc.py`

### TestFrontpageData

| Test | Description |
|------|-------------|
| `test_get_frontpagedata_returns_200` | Returns 200 |
| `test_get_frontpagedata_has_expected_keys` | Has works, editions keys |
| `test_get_frontpagedata_structure` | Dict with expected structure |
| `test_get_frontpagedata_matches_snapshot` | Matches snapshot |

### TestGenres

| Test | Description |
|------|-------------|
| `test_get_genres_returns_200` | Returns 200 |
| `test_get_genres_returns_list` | Returns list |
| `test_get_genres_not_empty` | At least 1 item |
| `test_genres_have_required_fields` | Has id, name |
| `test_get_genres_matches_snapshot` | Matches snapshot |

### TestCountries

| Test | Description |
|------|-------------|
| `test_get_countries_returns_200` | Returns 200 |
| `test_get_countries_returns_list` | Returns list |
| `test_get_countries_not_empty` | At least 1 item |
| `test_get_countries_matches_snapshot` | Matches snapshot |

### TestRoles

| Test | Description |
|------|-------------|
| `test_get_roles_returns_200` | Returns 200 |
| `test_get_roles_returns_list` | Returns list |
| `test_get_roles_for_work` | /api/roles/work |
| `test_get_roles_for_edition` | /api/roles/edition |
| `test_get_roles_matches_snapshot` | Matches snapshot |

### TestBindings, TestWorkTypes, TestShortTypes, TestMagazineTypes

Each has: returns_200, returns_list, matches_snapshot

### TestLatestCovers

| Test | Parameters | Description |
|------|------------|-------------|
| `test_get_latest_covers_returns_200` | 5 | Returns 200 |
| `test_get_latest_covers_returns_list` | 5 | Returns list |
| `test_get_latest_covers_respects_count` | 3 | At most 3 items |
| `test_get_latest_covers_matches_snapshot` | 5 | Matches snapshot |

---

## Works CRUD Tests

**File:** `tests/api/test_works.py`

### Helper Functions

```python
create_test_work(admin_client, person_id, genre_id=None,
                 title='Test Work', orig_title=None, pubyear=2025)
delete_test_work(admin_client, work_id)
```

### TestWorksCRUD

| Test | Description |
|------|-------------|
| `test_work_crud_lifecycle` | Full create/read/update/delete cycle |

**Lifecycle Steps:**
1. Save initial work count
2. Create work with title, author, genre
3. Verify work created with correct data
4. Update work (title, subtitle, description, misc)
5. Verify updates applied
6. Delete work
7. Verify count restored

### TestWorksEditorAuthorStr

Regression tests for two related bugs:
1. New works with only an editor produced `" (toim.)"` — `editions[0].editors`
   was empty because the first edition has no EditionContributors. Fixed by
   reading WorkContributor rows with role_id=3 directly.
2. Updating a work's contributor via `work_update()` left `author_str` stale
   because `work.contributions` was cached before `update_work_contributors()`
   ran. Fixed with `session.flush()` + `session.expire(work, ['authors',
   'contributions'])` before calling `update_author_str()`.

| Test | Description |
|------|-------------|
| `test_editor_only_work_has_author_str` | Work with role_id=3 contributor gets `"<name> (toim.)"` author_str |
| `test_update_work_to_editor_only_fixes_author_str` | Changing contributor from author to editor updates author_str correctly |

### TestWorksCreateValidation

| Test | Description |
|------|-------------|
| `test_create_work_without_title_fails` | Empty title returns 400 |
| `test_create_work_without_author_fails` | Empty contributions returns 400 |
| `test_create_work_without_auth_fails` | No auth returns 401/403/422 |

### TestWorksRead

| Test | Description |
|------|-------------|
| `test_get_existing_work` | Work 1 returns 200 with data |
| `test_get_work_has_expected_fields` | Has id, title, orig_title, pubyear, editions, contributions |

### TestWorksDelete

| Test | Description |
|------|-------------|
| `test_delete_work_without_auth_fails` | No auth returns 401/403/404/405 |
| `test_delete_nonexistent_work` | Invalid ID returns 400/404/500 |

---

## Editions CRUD Tests

**File:** `tests/api/test_editions.py`

### Helper Functions

```python
create_test_edition(admin_client, work_id, title='Test Edition',
                    pubyear=2025, editionnum=1, publisher_id=1)
update_test_edition(admin_client, edition_id, **fields)
delete_test_edition(admin_client, edition_id)
get_work_editions(admin_client, work_id)
```

### TestEditionsCRUD

| Test | Description |
|------|-------------|
| `test_edition_full_lifecycle` | Full edition CRUD with validation |

**Lifecycle Steps:**
1. Create work (auto-creates first edition)
2. Verify work has exactly 1 edition
3. Edit first edition (title, subtitle, pubyear)
4. Verify edits persisted
5. Add second edition
6. Verify work has 2 editions
7. Edit second edition (title, pages)
8. Verify edits persisted
9. Delete first edition
10. Verify work has 1 edition
11. Try to delete last edition (should fail with 400)
12. Delete work (cleanup)

### TestEditionsCreateValidation

| Test | Description |
|------|-------------|
| `test_create_edition_without_work_id_fails` | Missing work_id returns 400 |
| `test_create_edition_with_invalid_work_id_fails` | Invalid work_id returns 400 |
| `test_create_edition_without_auth_fails` | No auth returns 401/403/422 |

### TestEditionsRead

| Test | Description |
|------|-------------|
| `test_get_existing_edition` | Edition 1 returns 200 with data |
| `test_get_edition_has_expected_fields` | Has id, title, pubyear, work |

### TestEditionsCopy

| Test | Description |
|------|-------------|
| `test_copy_edition_and_verify_fields` | Copy edition 86 and verify all fields |
| `test_copy_edition_without_auth_fails` | No auth returns 401/403/422 |
| `test_copy_nonexistent_edition_fails` | Invalid ID returns 400/404/500 |

**Copy Lifecycle Steps:**
1. Get edition 86 to capture original values
2. Copy edition via POST /api/editions/86/copy
3. Verify all fields were copied correctly:
   - Basic fields: title, subtitle, pubyear, editionnum, version, isbn,
     printedin, pubseriesnum, coll_info, pages, size, dustcover,
     coverimage, misc
   - Related entities: publisher, pubseries, binding, format
   - Work associations (via parts)
   - Contributions
4. Delete the copy to clean up

**Parameter Values:**
- Source edition ID: 86
- Expected response: New edition ID (different from source)

---

## Work Shorts Tests

**File:** `tests/api/test_work_shorts.py`

Tests for the `/api/works/shorts/<workid>` endpoint that retrieves short
stories contained in an omnibus or anthology work.

### TestWorkShorts

| Test | Description |
|------|-------------|
| `test_get_work_shorts_omnibus_171` | Verify 12 shorts with correct data |
| `test_get_work_shorts_has_required_fields` | Verify required fields present |
| `test_get_work_shorts_nonexistent_work` | Handle nonexistent work ID |
| `test_get_work_shorts_work_without_shorts` | Work without shorts returns list |

**Snapshot Test Details (test_get_work_shorts_omnibus_171):**

Uses snapshot: `work_shorts_171.json`

- Work ID: 171 ("Välitiloja")
- Expected count: 12 short stories
- Verifies for each short:
  - ID matches snapshot
  - Title matches snapshot
  - Original title matches snapshot
  - Publication year matches snapshot
  - Story type (id and name) matches snapshot
  - Author IDs and names match snapshot

---

## Edition Shorts Tests

**File:** `tests/api/test_edition_shorts.py`

Tests for edition-to-shortstory relationships. These tests ensure API
responses remain unchanged after migration 001 (ShortStory refactoring).

### TestEditionShorts

| Test | Description |
|------|-------------|
| `test_edition_shorts_count_and_ids` | Verify 12 shorts in edition 242 |
| `test_edition_shorts_has_required_fields` | Verify id, title, authors |
| `test_edition_shorts_author_fields` | Verify author id and name |
| `test_edition_without_shorts` | Edition 86 returns empty list |
| `test_edition_shorts_nonexistent_edition` | Handle invalid edition ID |

**Snapshot:** `edition_shorts_242.json`
- Edition 242: "Välitiloja" (2020)
- Expected count: 12 short stories
- Verifies IDs, titles, authors match snapshot

### TestShortEditions

| Test | Description |
|------|-------------|
| `test_short_has_editions` | Short 406 has editions list |
| `test_short_editions_have_required_fields` | Editions have id, title |
| `test_short_authors_preserved` | Author IDs match snapshot |

**Snapshot:** `short_406.json`
- Short 406: "William Wilson" (multi-edition short)
- Has at least 2 editions

### TestEditionShortsBackwardCompat

| Test | Description |
|------|-------------|
| `test_edition_shorts_response_format` | Verify response structure |
| `test_short_response_format` | Verify editions list format |

**Purpose:** Ensure API clients don't break after schema
migration.

---

## Person Shorts Tests

**File:** `tests/api/test_person_shorts.py`

Tests for person-to-shortstory relationships via `/api/people/{id}/shorts`.

### TestPersonShorts

| Test | Description |
|------|-------------|
| `test_person_shorts_count_and_ids` | Person 3238 has 44 shorts |
| `test_person_shorts_has_required_fields` | id, title, contributors present |
| `test_person_shorts_contributor_structure` | Contributor has person/role |
| `test_person_shorts_includes_person_as_contributor` | Person in contributors |
| `test_person_shorts_nonexistent_person` | Handle invalid person ID |
| `test_person_without_shorts` | Person without shorts returns list |

**Snapshot:** `person_shorts_3238.json`
- Person 3238: Elo, Eija (Finnish SF author)
- Expected count: 44 short stories
- Verifies IDs, titles, contributors match

### TestPersonShortsBackwardCompat

| Test | Description |
|------|-------------|
| `test_person_shorts_response_format` | Response structure valid |
| `test_person_shorts_contributor_roles` | Role assignments preserved |

**Purpose:** Ensure contributor relationships preserved after migration.

---

## Person Tests

**File:** `tests/api/test_persons.py`

Tests for person-related endpoints not covered by other test files.
Includes list, articles, chiefeditor, issue-contributions, tags, and CRUD.

### TestPersonChiefEditor

| Test | Description |
|------|-------------|
| `test_chiefeditor_returns_200` | GET /api/people/{id}/chiefeditor returns 200 |
| `test_chiefeditor_returns_issue_data` | Returns issue info for chief editor |
| `test_chiefeditor_nonexistent_person` | Handle invalid person ID |
| `test_chiefeditor_person_without_issues` | Handle person not chief editor |

**Test Data:**
- Person 900: Nikkonen, Raimo (chief editor for 172 issues)

### TestPersonIssueContributions

| Test | Description |
|------|-------------|
| `test_issue_contributions_returns_200` | GET returns 200 |
| `test_issue_contributions_returns_list` | Returns list format |
| `test_issue_contributions_has_fields` | Contributions have expected fields |
| `test_issue_contributions_nonexistent_person` | Handle invalid ID |
| `test_issue_contributions_person_without_contribs` | Handle no contributions |

**Test Data:**
- Person 8: Selkala, Ulla (167 issue contributions)

### TestPersonArticles

| Test | Description |
|------|-------------|
| `test_articles_returns_200` | GET /api/people/{id}/articles returns 200 |
| `test_articles_returns_list` | Returns list format |
| `test_articles_nonexistent_person` | Handle invalid person ID |

### TestPersonTags

| Test | Description |
|------|-------------|
| `test_add_tag_requires_auth` | PUT /api/person/{id}/tags/{tagid} requires auth |
| `test_remove_tag_requires_auth` | DELETE requires authentication |
| `test_add_tag_invalid_ids` | Invalid IDs return error |
| `test_remove_tag_invalid_ids` | Invalid IDs return error |

### TestPersonCRUD

| Test | Description |
|------|-------------|
| `test_create_person` | POST /api/people creates person |
| `test_create_person_skips_empty_links` | POST /api/people with the form's empty link row (`{'link': ''}`) and one real link saves only the real link (`person_add` skips rows without an address, as `person_update` does); the person is deleted afterwards |
| `test_create_person_without_auth_fails` | No auth returns 401/403/422 |
| `test_update_person_without_auth_fails` | No auth returns 401/403/422 |
| `test_delete_person_without_auth_fails` | No auth returns 401/403/404/405 |

**Person Create Format:**
```json
{
  "data": {
    "name": "Last, First",
    "first_name": "First",
    "last_name": "Last",
    "dob": 1990,
    "nationality": {"id": 1}
  }
}
```

### TestPersonCRUDLifecycle

| Test | Description |
|------|-------------|
| `test_person_lifecycle` | Create -> update -> delete cycle |

**Lifecycle Steps:**
1. Create person with POST /api/people
2. Verify person exists with GET /api/people/{id}
3. Update person with PUT /api/people
4. Delete person with DELETE /api/people/{id}

### Person Field Tests (api/test_person_fields.py)

As the issue field tests, for the eleven plain columns of a person.

| Test | Description |
|------|-------------|
| `test_new_person_saves_every_field` | POST with every field: stored as given, one "Uusi" row |
| `test_new_person_with_only_a_name` | `alt_name` and `fullname` get the name, the others null |
| `test_person_saved_unchanged_logs_nothing` | PUT the same values: nothing changed or logged |
| `test_person_field_changed_and_emptied` (×11) | PUT one field, then null (not the name): only it changes; logged with its Finnish name and the old value |
| `test_person_wrong_value_saves_nothing` (×5) | PUT an empty name or a text too long, with another good field: refused, nothing saved or logged |
| `test_person_empty_text_is_no_change` (×2) | null stored and "" sent, and the other way: nothing changed or logged |
| `test_person_empty_qid_keeps_the_image` (×3) | the QID null or "", stored and sent, with a new birth year: the image stays, only the year is logged (the image was deleted) |

---

## Short Story Tests

**File:** `tests/api/test_shorts.py`

Tests for short story endpoints not covered by other test files.
Includes story types, tags, latest, similar, awarded, and CRUD.

### TestShortTypes

| Test | Description |
|------|-------------|
| `test_shorttypes_returns_200` | GET /api/shorttypes returns 200 |
| `test_shorttypes_returns_list` | Returns list format |
| `test_shorttypes_has_expected_count` | Returns 9 story types |
| `test_shorttypes_has_required_fields` | Types have id and name |
| `test_shorttypes_includes_novelli` | Includes 'Novelli' type |

### TestSimilarShorts

| Test | Description |
|------|-------------|
| `test_similar_shorts_returns_200` | GET /api/shorts/{id}/similar returns 200 |
| `test_similar_shorts_returns_list` | Returns list format |
| `test_similar_shorts_nonexistent` | Handle nonexistent short |

### TestShortAwarded

| Test | Description |
|------|-------------|
| `test_short_awarded_returns_200` | GET /api/shorts/{id}/awarded returns 200 |
| `test_short_awarded_returns_list` | Returns list format |
| `test_short_awarded_has_awards` | Short 4918 has awards |
| `test_short_awarded_has_fields` | Awards have expected fields |
| `test_short_awarded_nonexistent` | Handle nonexistent short |
| `test_short_without_awards` | Handle short without awards |

**Test Data:**
- Short 4918: "Taivaan ja helvetin avoliitto" (3 awards)

### TestStoryTags

| Test | Description |
|------|-------------|
| `test_add_tag_requires_auth` | PUT /api/story/{id}/tags/{tagid} requires auth |
| `test_remove_tag_requires_auth` | DELETE requires authentication |
| `test_add_tag_invalid_ids` | Invalid IDs return error |
| `test_remove_tag_invalid_ids` | Invalid IDs return error |

### TestShortCRUD

| Test | Description |
|------|-------------|
| `test_create_short_requires_auth` | POST /api/shorts requires auth |
| `test_update_short_requires_auth` | PUT /api/shorts requires auth |
| `test_delete_short_requires_auth` | DELETE requires auth |
| `test_get_short_returns_200` | GET /api/shorts/{id} returns 200 |
| `test_get_short_has_fields` | Short has id, title, and notes |

### TestShortCRUDLifecycle

| Test | Description |
|------|-------------|
| `test_short_lifecycle` | Create -> update -> delete cycle |
| `test_short_notes_lifecycle` | Create with notes, verify, update notes, verify |
| `test_short_notes_null_by_default` | Short created without notes returns notes as null |

### TestShortLinks (2 tests)

Story links (`storylink`, migration 060) in `POST`/`PUT /api/shorts`
and `GET /api/shorts/{id}`. Each test makes its own story
("Linkkitesti novelli") and deletes it.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_story_links_save_and_read` | create with `https://example.org/a` (A) and an empty row; update to `https://example.org/b` (no description) and an empty row | GET `links` is `[{id, link, description}]`: first only A, then only b; the empty rows dropped; delete of a story with links 200 |
| `test_story_link_change_logged` | update to one link; the same link again | one `Linkit` row in the story's history (`Novelli`) after each |

### TestShortTypeNames

Verifies all 9 story types are returned by the API.

| Test | Description |
|------|-------------|
| `test_all_type_names_match` | All 9 types match expected names |
| `test_type_ids_sequential` | Type IDs are 1-9 sequential |

**Expected Types:**
- 1: Novelli, 2: Pitkä novelli, 3: Pienoisromaani,
  4: Runo, 5: Raapale, 6: Filk-laulu,
  7: Artikkeli, 8: Esipuhe, 9: Jälkisanat

### TestShortStoryTypeField

Verifies type field for specific shorts of different types.

| Test | Description |
|------|-------------|
| `test_novelli_type` | Short 11 has type Novelli (1) |
| `test_pitka_novelli_type` | Short 83 has Pitkä novelli (2) |
| `test_pienoisromaani_type` | Short 46 has Pienoisromaani (3) |
| `test_runo_type` | Short 17 has Runo (4) |
| `test_raapale_type` | Short 14024 has Raapale (5) |
| `test_artikkeli_type` | Short 19 has Artikkeli (7) |
| `test_type_field_structure` | Type has id and name keys |

### TestShortCRUDWithTypes

Tests CRUD operations with story types (requires auth).

| Test | Description |
|------|-------------|
| `test_create_short_default_type` | Create without type defaults to Novelli |
| `test_create_short_with_runo_type` | Create with type=4 sets Runo |
| `test_create_short_with_artikkeli_type` | Create with type=7 sets Artikkeli |
| `test_create_short_invalid_type` | Create with type=999 fails |
| `test_update_short_changes_type` | Update changes type from Novelli to Runo |
| `test_update_short_preserves_type` | Update without type field preserves existing type |

**Helper Method:**
```python
_short_create_data(title, type_id=None) -> dict
```
Creates short story payload with required fields
(title, contributors, genres, tags).

### TestShortContributorRealPerson (1 test)

Tests that `real_person_id` (pseudonym tracking) is stored and
returned when creating a short story contributor.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_short_contributor_real_person_stored` | person_id=persons[0], real_person_id=persons[1], role_id=1 | contributors[0].real_person.id == persons[1].id |

---

## Award Tests

**File:** `tests/api/test_awards.py`

Tests for award-related endpoints not covered by other test files.
Includes award types, categories, filter, work awards, and admin endpoints.

### TestAwardsList

| Test | Description |
|------|-------------|
| `test_list_awards_returns_200` | GET /api/awards returns 200 |
| `test_list_awards_returns_list` | Returns list format |
| `test_list_awards_has_required_fields` | Awards have id and name |
| `test_list_awards_includes_hugo` | Includes Hugo award |

### TestAwardsListCounts

| Test | Description |
|------|-------------|
| `test_winner_count_and_years` | Every award's `winner_count`, `first_year`, `last_year` equal SQL over `awarded` (0 and null without winners); Hugo has winners |

### TestAwardGet

| Test | Description |
|------|-------------|
| `test_get_award_returns_200` | GET /api/awards/{id} returns 200 |
| `test_get_award_has_fields` | Award has id and name |

**Test Data:**
- Award 2: "Hugo" award

### TestAwardsByType

| Test | Description |
|------|-------------|
| `test_awards_by_type_person` | GET /api/awards/type/person |
| `test_awards_by_type_work` | GET /api/awards/type/work |
| `test_awards_by_type_story` | GET /api/awards/type/story |
| `test_awards_by_type_invalid` | Invalid type returns 400 |

**Note:** Valid types are: person, work, story

### TestAwardCategories

| Test | Description |
|------|-------------|
| `test_categories_for_type_person` | GET /api/awards/categories/person |
| `test_categories_for_type_work` | GET /api/awards/categories/work |
| `test_categories_for_type_story` | GET /api/awards/categories/story |
| `test_categories_for_type_invalid` | Invalid type returns 400 |
| `test_categories_numeric_id` | Numeric ID treated as type |

### TestAwardsFilter

| Test | Description |
|------|-------------|
| `test_filter_awards_returns_200` | GET /api/awards/filter/{filter} |
| `test_filter_awards_returns_list` | Returns list format |
| `test_filter_awards_finds_matches` | Finds matching awards |
| `test_filter_awards_empty` | Nonexistent filter returns empty |

### TestWorkAwarded

| Test | Description |
|------|-------------|
| `test_work_awarded_returns_200` | GET /api/works/{id}/awarded |
| `test_work_awarded_returns_list` | Returns list format |
| `test_work_awarded_returns_data` | Returns data structure |
| `test_work_awarded_nonexistent` | Handle nonexistent work |
| `test_work_without_awards` | Handle work without awards |

### TestAwardAdminEndpoints

| Test | Description |
|------|-------------|
| `test_add_work_awards_with_auth` | PUT /api/awards/works/awards |
| `test_add_person_awards_with_auth` | PUT /api/awards/people/awards |
| `test_save_awarded_processes_request` | POST /api/awarded |
| `test_save_awarded_with_auth` | POST /api/awarded with auth |

**Note:** Some endpoints have decorator order issues that may bypass auth.

### TestAwardUpdate

Tests for `PUT /api/awards` (update award name, description, domestic).
Requires admin auth. Awards are restored to original state after each
mutating test.

| Test | Description |
|------|-------------|
| `test_update_award_requires_auth` | PUT /api/awards requires admin auth |
| `test_update_award_invalid_id` | Non-existent id=999999999 returns 404 |
| `test_update_award_missing_id` | Missing id field returns 400 |
| `test_update_award_empty_name` | Empty name string returns 400 |
| `test_update_award_no_changes_returns_ok` | Submitting unchanged fields returns 200 |
| `test_update_award_name_and_restore` | Update name, verify GET, restore; id=FOREIGN_AWARD_ID |
| `test_update_award_description` | Update description, verify GET, restore; id=DOMESTIC_AWARD_ID |
| `test_update_award_domestic_flag` | Toggle domestic bool, verify GET, restore; id=FOREIGN_AWARD_ID |
| `test_update_award_links_added` | Add 2 links, verify GET returns both with link+description; cleared after |
| `test_update_award_links_cleared` | Empty links list removes all links; GET returns [] |
| `test_update_award_links_replaced` | Second PUT with different links replaces the first set |

---

## Award Import Tests

**Files:** `tests/api/test_award_import_preview.py` (test DB) and
`tests/api/test_award_import_wikipedia.py` (pure parsers). Pages are captured
excerpts in `tests/fixtures/awards/`; `_get` is patched, so no network.

**Fixtures / helpers (preview):** `award_id` runs migration 067 twice
(idempotent) and deletes the award, its winners and its category afterwards;
`preview` calls GET /api/awards/:id/import/preview as admin with
`kalevi_jantti_excerpt.html` as the page.

**Test data (golden):** the collection "Älä maksa lautturille" (1993 winner)
and the novel "Teemestarin kirja" (2012); no other book in the excerpt is in
the database.

| Test | Input | Assertions |
|------|-------|------------|
| `test_migration_adds_the_award_with_its_category` | migration 067, twice | domestic award, one category (Paras kaunokirjallinen teos), one Wikipedia link, has an import source |
| `test_a_collection_and_a_novel_win_in_the_same_category` | preview | the two known books are `new`, with year and the award's category; no errors |
| `test_saved_winners_keep_their_category_and_are_not_offered_again` | POST /api/awards/:id/import with both | two `awarded` rows with year and category; a new preview counts 2 awarded, 0 new, 18 not found |

Kalevi Jäntti in the parser tests:

| Test | Input | Assertions |
|------|-------|------------|
| `test_kalevi_jantti_pairs_the_lines_of_author_and_title_cells` | the excerpt: header and one row of each kind | 20 winners: each author gets the books on the same line; one author's books on two lines; "ei jaettu" and a prize for no named book give none; footnotes dropped |
| `test_title_lines_that_do_not_pair_with_authors_list_every_author` | two authors, one line of two titles | both titles with "A & B" |

---

## Tag Tests

**File:** `tests/api/test_tags.py`

Tests for tag-related endpoints not covered by other test files.
Includes tags quick, form info, merge, types, search, and CRUD lifecycle.

### TestTagsQuick

| Test | Description |
|------|-------------|
| `test_tagsquick_returns_200` | GET /api/tagsquick returns 200 |
| `test_tagsquick_returns_list` | Returns list format |
| `test_tagsquick_has_required_fields` | Tags have id and name |
| `test_tagsquick_has_counts` | Tags have usage counts (workcount, etc.) |

### TestTagFormInfo

| Test | Description |
|------|-------------|
| `test_tag_form_returns_200` | GET /api/tags/form/{id} returns 200 |
| `test_tag_form_returns_data` | Returns tag data |
| `test_tag_form_invalid_id` | Invalid ID returns 400 |

### TestTagTypes

| Test | Description |
|------|-------------|
| `test_tag_types_returns_200` | GET /api/tags/types returns 200 |
| `test_tag_types_returns_list` | Returns list format |
| `test_tag_types_has_required_fields` | Types have id and name |

### TestTagMerge

| Test | Description |
|------|-------------|
| `test_merge_requires_auth` | POST /api/tags/{source}/merge/{target} requires auth |
| `test_merge_invalid_source_id` | Invalid source ID returns 400 |
| `test_merge_invalid_target_id` | Invalid target ID returns 400 |
| `test_merge_nonexistent_tags` | Handle nonexistent tags |

### TestTagCRUDLifecycle

| Test | Description |
|------|-------------|
| `test_tag_lifecycle` | Create -> update -> delete cycle |
| `test_tag_merge_lifecycle` | Create two tags and merge |

**Tag Create Format:**
```json
{
  "data": {
    "name": "Tag Name"
  }
}
```

### TestTagSearch

| Test | Description |
|------|-------------|
| `test_tag_search_returns_200` | GET /api/tags?search={pattern} returns 200 |
| `test_tag_search_returns_list` | Returns list format |
| `test_tag_search_no_results` | Nonexistent pattern returns empty |
| `test_tag_search_invalid_param` | Invalid param returns 400 |

---

## Work Extra Tests

**File:** `tests/api/test_works_extra.py`

Tests for work-related endpoints not covered by other test files.
Includes omnibus, work types, work tags, random incomplete, and shorts save.

### TestWorkOmnibus

| Test | Description |
|------|-------------|
| `test_get_omnibus_returns_200` | GET /api/works/{id}/omnibus returns 200 |
| `test_get_omnibus_returns_data` | Returns data structure |
| `test_get_omnibus_nonexistent_work` | Handle nonexistent work |
| `test_create_omnibus_requires_auth` | POST /api/works/omnibus requires auth |
| `test_create_omnibus_with_auth` | POST with auth processes request |
| `test_create_omnibus_missing_fields` | Missing fields returns error |

### TestWorkTags

| Test | Description |
|------|-------------|
| `test_add_tag_requires_auth` | PUT /api/work/{id}/tags/{tagid} requires auth |
| `test_remove_tag_requires_auth` | DELETE requires authentication |
| `test_add_tag_invalid_work_id` | Invalid work ID returns 400 |
| `test_add_tag_invalid_tag_id` | Invalid tag ID returns 400 |
| `test_remove_tag_invalid_ids` | Invalid IDs return 400 |
| `test_add_tag_nonexistent_work` | Nonexistent work handles gracefully |
| `test_add_tag_nonexistent_tag` | Nonexistent tag handles gracefully |

### TestRandomIncompleteWorks

| Test | Description |
|------|-------------|
| `test_random_incomplete_processes_request` | POST processes request |
| `test_random_incomplete_with_count` | Count parameter works |
| `test_random_incomplete_with_missing_fields` | missing_fields filter works |
| `test_random_incomplete_kirjasampo_link` | `kirjasampo_link`: total is the works without a Kirjasampo link minus those with the missing-from-Kirjasampo tag (by id); a work given the tag is left out |
| `test_random_incomplete_invalid_count` | Invalid count handles gracefully |
| `test_random_incomplete_works_are_slim_and_batched` (in `test_list_payloads.py`) | count 100, `adaptation_link`: 100 works in at most 20 queries; each has only id, title, work_type, contributions (person, role), editions (id) and tags (id, name), and three of them match GET /api/works/{id} |

### TestWorkShortsSave

| Test | Description |
|------|-------------|
| `test_save_work_shorts_post` | POST /api/works/shorts processes request |
| `test_save_work_shorts_put` | PUT /api/works/shorts processes request |
| `test_save_work_shorts_invalid_work` | Invalid work_id handles gracefully |
| `test_save_work_shorts_roundtrip` | Remove last short and restore; verifies set equality via GET /api/works/shorts/27 |
| `test_save_work_shorts_order` | Rotate order (last→first), verify both GET /api/works/shorts/27 and GET /api/works/27 return shorts in saved position order, then restore |

### TestWorkTagsLifecycle

| Test | Description |
|------|-------------|
| `test_work_tag_add_remove_cycle` | Add tag -> verify -> remove tag cycle |

---

## Edition Extra Tests

**File:** `tests/api/test_editions_extra.py`

Tests for edition-related endpoints not covered by other test files.
Includes changes, work, owners, wishlist, and images.

### TestEditionChanges

| Test | Description |
|------|-------------|
| `test_edition_changes_returns_200` | GET /api/editions/{id}/changes returns 200 |
| `test_edition_changes_returns_data` | Returns data structure |
| `test_edition_changes_nonexistent` | Handle nonexistent edition |

### TestEditionWork

| Test | Description |
|------|-------------|
| `test_edition_work_returns_200` | GET /api/editions/{id}/work returns 200 |
| `test_edition_work_returns_work_id` | Returns work ID or dict |
| `test_edition_work_nonexistent` | Handle nonexistent edition |

### TestEditionOwners

| Test | Description |
|------|-------------|
| `test_edition_owners_processes_request` | GET /api/editions/{id}/owners (xfail) |
| `test_edition_owners_nonexistent` | Handle nonexistent edition (xfail) |
| `test_edition_owners_invalid_id` | Invalid ID returns 400 |
| `test_edition_owner_person_returns_200` | GET /api/editions/{id}/owner/{pid} |
| `test_edition_owner_person_invalid_ids` | Invalid IDs return 400 |

**Note:** The `/api/editions/{id}/owners` endpoint has a schema bug
(`many` is invalid keyword for User) causing errors.

### TestEditionsOwned

| Test | Description |
|------|-------------|
| `test_editions_owned_returns_200` | GET /api/editions/owned/{userid} returns 200 |
| `test_editions_owned_returns_list` | Returns list format |
| `test_editions_owned_nonexistent_user` | Handle nonexistent user |
| `test_editions_owned_invalid_id` | Invalid ID returns 400 |

### TestEditionOwnerModify

| Test | Description |
|------|-------------|
| `test_delete_owner_requires_auth` | DELETE requires authentication |
| `test_delete_owner_invalid_ids` | Invalid IDs return 400 |
| `test_delete_owner_nonexistent` | Handle nonexistent owner |
| `test_update_owner_requires_auth` | PUT requires authentication |
| `test_update_owner_with_auth` | PUT with auth processes request |

### TestEditionWishlist

| Test | Description |
|------|-------------|
| `test_wishlist_processes_request` | GET /api/editions/{id}/wishlist |
| `test_wishlist_nonexistent_edition` | Handle nonexistent edition |
| `test_user_wishlist_returns_200` | GET /api/editions/wishlist/{userid} |
| `test_user_wishlist_returns_list` | Returns list format |
| `test_user_wishlist_check_returns_200` | GET /api/editions/{id}/wishlist/{uid} |
| `test_user_wishlist_check_returns_data` | Returns data |

**Note:** The `/api/editions/{id}/wishlist` endpoint has a SQLAlchemy bug
(relationship comparison issue) causing 500 errors.

### TestEditionWishlistModify

| Test | Description |
|------|-------------|
| `test_add_to_wishlist_processes_request` | PUT processes request |
| `test_remove_from_wishlist_processes_request` | DELETE processes request |
| `test_add_to_wishlist_with_auth` | PUT with auth processes |
| `test_remove_from_wishlist_with_auth` | DELETE with auth processes |

**Security Note:** Wishlist PUT/DELETE endpoints are missing auth decorators.

### TestEditionImages

| Test | Description |
|------|-------------|
| `test_upload_image_requires_auth` | POST requires authentication |
| `test_upload_image_requires_file` | POST requires file data |
| `test_delete_image_requires_auth` | DELETE requires authentication |
| `test_delete_image_nonexistent` | Handle nonexistent image |

---

## Magazine & Issue Tests

**File:** `tests/api/test_magazines_issues.py`

Tests for magazine and issue endpoints including CRUD operations,
tags, contributors, covers, and sizes.

### TestMagazineList

| Test | Description |
|------|-------------|
| `test_magazines_list_returns_200` | GET /api/magazines returns 200 |
| `test_magazines_list_returns_list` | Returns list format |
| `test_magazines_list_has_required_fields` | Magazines have id and name |

### TestMagazineGet

| Test | Description |
|------|-------------|
| `test_magazine_get_returns_200` | GET /api/magazines/{id} returns 200 |
| `test_magazine_get_has_fields` | Magazine has required fields |
| `test_current_editor_is_the_latest_issues_editor` | Tähtivaeltaja (47): `current_issue` = the latest issue with a Päätoimittaja (SQL by count, year, number); `current_editors` = its editors with id, name, alt_name |
| `test_no_issues_no_current_editor` | Finncon-lehti (12, no issues): `current_editors` [] and `current_issue` null |
| `test_magazine_get_invalid_id` | Invalid ID returns 400 |

### TestMagazineUpdate

| Test | Description |
|------|-------------|
| `test_update_magazine_requires_auth` | PUT requires authentication |
| `test_update_magazine_with_auth` | PUT with auth processes request |
| `test_update_magazine_missing_data` | Missing data returns error (xfail) |

### TestMagazineStubs

`GET /api/magazines/{id}/publisher` and `GET /api/magazines/{id}/tags`
are stubs that return `("", 0)`. The frontend calls neither. They are
pinned as they are, so that the FastAPI migration has to decide about
them. Fixture: `client`.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_stub_answers_status_0_without_a_body` (×2) | `publisher`, `tags`; magazine 12 | status 0, empty body |
| `test_stub_does_not_look_at_the_id` (×2) | `publisher`, `tags`; id `abc` | status 0, empty body |

### TestIssueGet

| Test | Description |
|------|-------------|
| `test_issue_get_returns_200` | GET /api/issues/{id} returns 200 |
| `test_issue_get_has_fields` | Issue has required fields |
| `test_previous_and_next_issue_named` | Tähtivaeltaja 2 / 2000 (767): `prev_cover_number` 1 / 2000 and `next_cover_number` 3 / 2000, matching `prev` and `next` |
| `test_issue_get_invalid_id` | Invalid ID returns 400 |

### TestIssueUpdate

| Test | Description |
|------|-------------|
| `test_update_issue_requires_auth` | PUT requires authentication |
| `test_update_issue_with_auth` | PUT with auth processes request |
| `test_update_issue_missing_id` | Missing ID returns error (xfail) |

### Issue Field Tests (api/test_issue_fields.py)

`FIELDS` lists the eleven plain columns with two values and the change log's name for each. Every test makes and deletes its own issue.

| Test | Description |
|------|-------------|
| `test_new_issue_saves_every_field` | POST with every field: stored as given, one "Uusi" row |
| `test_new_issue_without_fields` | POST with only `magazine_id`: every field null |
| `test_issue_saved_unchanged_logs_nothing` | PUT the same values: nothing changed or logged |
| `test_issue_field_changed_and_emptied` (×11) | PUT one field, then null: only it changes; logged with its Finnish name and the old value |
| `test_issue_wrong_value_saves_nothing` (×7) | PUT a number as text or a text too long, with another good field: refused, nothing saved or logged |

### Issue Delete Tests (TestIssueDelete)

| Test | Description |
|------|-------------|
| `test_delete_issue` (×6) | DELETE an issue that has a contributor, an editor, a cover image, a story, a tag, or all of them: 200, no rows left, the person and the story stay (contributors and images used to answer 500) |

### TestIssueContributors

| Test | Description |
|------|-------------|
| `test_contributors_get_returns_200` | GET returns 200 (xfail) |
| `test_contributors_get_returns_data` | Returns data (xfail) |
| `test_contributors_get_nonexistent` | Handle nonexistent (xfail) |
| `test_contributors_get_invalid_id` | Invalid ID returns 400 |
| `test_contributors_update_requires_auth` | POST requires auth |
| `test_contributors_update_with_auth` | POST with auth processes |

**Note:** GET endpoint has backend bug (returns list instead of Response).

### TestIssueTags

| Test | Description |
|------|-------------|
| `test_issue_tags_get_returns_200` | GET returns 200 (xfail) |
| `test_issue_tags_get_returns_data` | Returns data (xfail) |
| `test_issue_tags_get_invalid_id` | Invalid ID returns 400 (xfail) |
| `test_add_tag_requires_auth` | PUT requires auth |
| `test_remove_tag_requires_auth` | DELETE requires auth |
| `test_add_tag_with_auth` | PUT with auth processes |
| `test_add_tag_invalid_ids` | Invalid IDs return 400 |

**Note:** GET endpoint has backend bug (parameter name mismatch).

### TestIssueShorts

| Test | Description |
|------|-------------|
| `test_save_issue_shorts_requires_auth` | PUT requires auth |
| `test_save_issue_shorts_with_auth` | PUT with auth processes |
| `test_contents_keep_the_saved_order` | Saves the first issue with 3+ stories in reverse order, re-inserts the first row so it is physically last; GET /api/issues/:id `stories` and GET /api/issues/:id/shorts keep the saved order. Restores the old order. |

### TestIssueArticles

| Test | Description |
|------|-------------|
| `test_save_issue_articles_requires_auth` | PUT requires auth |
| `test_save_issue_articles_with_auth` | PUT with auth processes |

### TestIssueSizes

| Test | Description |
|------|-------------|
| `test_issue_sizes_returns_200` | GET /api/issues/sizes returns 200 |
| `test_issue_sizes_returns_list` | Returns list format |

### TestIssueCovers

| Test | Description |
|------|-------------|
| `test_upload_cover_requires_auth` | POST requires auth |
| `test_upload_cover_requires_file` | POST requires file data |
| `test_delete_cover_requires_auth` | DELETE requires auth |
| `test_delete_cover_with_auth` | DELETE with auth processes |

---

## Publisher & Series Tests

**File:** `tests/api/test_series_publishers.py`

Tests for publisher, publication series, and book series endpoints
including list, get, update, and filter operations.

### Test Data

```python
BASIC_PUBLISHER_ID = 150      # Kirjayhtymä (large publisher)
SMALL_PUBLISHER_ID = 446      # Hertta-kustannus (small publisher)
BASIC_PUBSERIES_ID = 1        # "10mk:n romaaneja"
SCIFI_PUBSERIES_ID = 33       # "GALAXY Scifi"
BASIC_BOOKSERIES_ID = 410     # "Tarzan" (many books, one author)
MULTI_AUTHOR_BOOKSERIES_ID = 519  # "Linnunradan käsikirjat liftareille"
```

### TestPublisherList

| Test | Description |
|------|-------------|
| `test_publishers_list_returns_200` | GET /api/publishers returns 200 |
| `test_publishers_list_returns_list` | Returns list format |
| `test_publishers_list_has_required_fields` | Publishers have id and name |

### TestPublisherGet

| Test | Description |
|------|-------------|
| `test_publisher_get_returns_200` | GET /api/publishers/{id} returns 200 |
| `test_publisher_get_has_fields` | Publisher has required fields |
| `test_publisher_get_invalid_id` | Invalid ID returns 400 |

### TestPublisherUpdate

| Test | Description |
|------|-------------|
| `test_update_publisher_requires_auth` | PUT requires authentication |
| `test_update_publisher_with_auth` | PUT with auth processes request |
| `test_update_publisher_small` | Update small publisher |

### TestPublisherFilter

| Test | Description |
|------|-------------|
| `test_filter_publishers_returns_200` | GET /api/filter/publishers/{pattern} |
| `test_filter_publishers_returns_list` | Returns list format |
| `test_filter_publishers_short_pattern` | Short pattern returns 400 |
| `test_filter_publishers_no_results` | No matches returns empty list |

### TestPubSeriesList

| Test | Description |
|------|-------------|
| `test_pubseries_list_returns_200` | GET /api/pubseries returns 200 |
| `test_pubseries_list_returns_list` | Returns list format |
| `test_pubseries_list_has_required_fields` | PubSeries have id and name |

### TestPubSeriesGet

| Test | Description |
|------|-------------|
| `test_pubseries_get_returns_200` | GET /api/pubseries/{id} returns 200 |
| `test_pubseries_get_has_fields` | PubSeries has required fields |
| `test_pubseries_get_invalid_id` | Invalid ID returns 400 |

### TestPubSeriesUpdate

| Test | Description |
|------|-------------|
| `test_update_pubseries_requires_auth` | PUT requires authentication |
| `test_update_pubseries_with_auth` | PUT with auth processes request |
| `test_update_pubseries_scifi` | Update sci-fi series |

### TestPubSeriesFilter

| Test | Description |
|------|-------------|
| `test_filter_pubseries_returns_200` | GET /api/filter/pubseries/{pattern} |
| `test_filter_pubseries_returns_list` | Returns list format |
| `test_filter_pubseries_short_pattern` | Short pattern returns 400 |
| `test_filter_pubseries_no_results` | No matches returns empty list |

### TestBookSeriesList

| Test | Description |
|------|-------------|
| `test_bookseries_list_returns_200` | GET /api/bookseries returns 200 |
| `test_bookseries_list_returns_list` | Returns list format |
| `test_bookseries_list_has_required_fields` | BookSeries have id and name |

### TestBookSeriesGet

| Test | Description |
|------|-------------|
| `test_bookseries_get_returns_200` | GET /api/bookseries/{id} returns 200 |
| `test_bookseries_get_has_fields` | BookSeries has required fields |
| `test_bookseries_get_multi_author` | Multi-author series returns 200 |
| `test_bookseries_get_invalid_id` | Invalid ID returns 400 |

### TestBookSeriesUpdate

| Test | Description |
|------|-------------|
| `test_update_bookseries_requires_auth` | PUT requires authentication |
| `test_update_bookseries_with_auth` | PUT with auth processes request |
| `test_update_bookseries_multi_author` | Update multi-author series |

### TestBookSeriesFilter

| Test | Description |
|------|-------------|
| `test_filter_bookseries_returns_200` | GET /api/filter/bookseries/{pattern} |
| `test_filter_bookseries_returns_list` | Returns list format |
| `test_filter_bookseries_short_pattern` | Short pattern returns 400 |
| `test_filter_bookseries_no_results` | No matches returns empty list |

---

## Adding New Tests

When adding or modifying tests, update these files:

1. **tests/TEST_DOCUMENTATION.md** (this file)
   - Add test descriptions
   - Document parameter values
   - Explain expected behaviors

2. **tests/API_COVERAGE.md**
   - Update endpoint coverage status
   - Add test function references
   - Update test counts

3. **tests/fixtures/test_parameters.json**
   - Add new parameter sets for parameterized tests
   - Include descriptive notes

---

## Running Tests

```bash
# Run all API tests (auto-recreates test DB + snapshots)
pdm run pytest tests/api/ -v

# Skip DB setup for faster iteration
pdm run pytest tests/api/ -v --skip-db-setup

# Run specific test file
pdm run pytest tests/api/test_works.py -v

# Run specific test class
pdm run pytest tests/api/test_works.py::TestWorksCRUD -v

# Run with coverage
pdm run pytest tests/api/ --cov=app --cov-report=html

# Run the tests that need the network (left out otherwise)
pdm run pytest -m network
```

**Network:** the suite runs without it. `pytest.ini` has
`-m "not network"` in `addopts`, so the tests marked `network` are
left out unless `-m network` is given (the guard skips them where
that file is not read), and the guard of
`tests/support/netguard.py` fails any other test that tries to reach
another machine. Stub the call (`tests/support/stubs.py`) instead.

**Note:** The test runner automatically restores the test database
from the golden dump (`~/.local/share/suomisf/golden.dump`, see
"Test data (golden dump)"), applies the test migrations and creates
test users before running tests. It never reads the main database.
`--update-snapshots` also regenerates snapshots. Use
`--skip-db-setup` to skip all of this when iterating on tests.

---

## User Tests

### File: `test_users.py` (14 tests)

Tests for user-related endpoints: listing, retrieval,
stats/genres and stats/read-genres.

#### Fixtures

| Fixture | Scope | Description |
|---------|-------|-------------|
| `admin_client` | function | Logged-in admin API client |
| `valid_user_id` | function | First user ID from GET /api/users |
| `unread_work` | function | An `UnreadWork`: Test User's id, the first work with a genre that the user has not marked read, and its genres (`id`, `abbr`, `name`). `mark_read()` adds the `userwork` row; the fixture removes it afterwards |

#### TestUserList (3 tests)

Tests for `GET /api/users`.

| Test | Description | Assertions |
|------|-------------|------------|
| `test_users_list_returns_200` | Endpoint returns 200 | Status 200 |
| `test_users_list_returns_list` | Response is a list | isinstance(data, list) |
| `test_users_list_has_required_fields` | Users have id, name | 'id' in user, 'name' in user |

#### TestUserGet (2 tests)

Tests for `GET /api/users/{id}`.

| Test | Parameters | Assertions |
|------|------------|------------|
| `test_user_get_returns_200` | valid_user_id | Status 200 |
| `test_user_get_has_fields` | valid_user_id | 'id' and 'name' in response |

#### TestUserStatsGenres (6 tests)

Tests for `GET /api/users/{id}/stats/genres`.
Returns genre counts for books owned by the user.

| Test | Parameters | Assertions |
|------|------------|------------|
| `test_user_genres_returns_200` | valid_user_id | Status 200 |
| `test_user_genres_returns_list` | valid_user_id | isinstance(data, list) |
| `test_user_genres_item_has_fields` | valid_user_id | id, name, abbr, count in genre |
| `test_user_genres_count_is_positive` | valid_user_id | count is int, count > 0 |
| `test_user_genres_nonexistent_user` | id=999999999 | Status 200, empty list |
| `test_user_genres_invalid_id` | id="invalid" | Status 500 |

#### TestUserStatsReadGenres (2 tests)

Tests for `GET /api/users/{id}/stats/read-genres`: genre counts of
the works the user has marked read, owned or not. `_read_genres()`
checks status 200 and that every entry has exactly `id`, `abbr`,
`name` and `count`.

| Test | Parameters | Assertions |
|------|------------|------------|
| `test_read_work_is_counted_in_each_of_its_genres` | `unread_work`; the route before and after `mark_read()` | each genre of the work is listed with its `id`, `abbr`, `name` and a count one higher than before; the other genres are unchanged |
| `test_unknown_user_has_an_empty_list` | id=999999999 | Status 200, `[]` |

#### TestGetMe (5 tests)

Tests for `GET /api/me`.
Returns the authenticated user's name and admin status from the
JWT token. Requires Bearer token in Authorization header.

| Test | Parameters | Assertions |
|------|------------|------------|
| `test_me_returns_200_when_authenticated` | admin JWT | Status 200 |
| `test_me_returns_name_and_is_admin` | admin JWT | 'name' and 'is_admin' in data |
| `test_me_admin_user_is_admin_true` | admin JWT | is_admin is True |
| `test_me_admin_user_name_matches` | admin JWT | name == TEST_ADMIN_NAME |
| `test_me_returns_401_without_token` | no token | Status 401 |

### Starting without the secret keys (test_startup_secrets.py)

Each test starts the app in a process of its own: invented keys, no `.env`,
a database address nothing answers at.

| Test | Input | Assertions |
|------|-------|------------|
| `test_production_does_not_start_without_its_keys` | FLASK_ENV=production; SECRET_KEY missing, empty or the public default; JWT_SECRET_TOKEN missing; both missing | stops, the last line names exactly the missing keys, no key value in the output |
| `test_check_lets_others_start` | production with both keys; development with none | the start goes on to the database |

### Whose ownership is saved (test_auth_user_data.py)

| Test | Input | Assertions |
|------|-------|------------|
| `test_own_id_in_the_other_field_does_not_open_ownership` | a signed-in user: POST and PUT /api/editions/owner with another user's id in the field the save uses and their own in the other | 403, the other user's book is unchanged |

### Email addresses in public answers (test_auth_user_data.py)

**Fixture:** `second_users_books` gives the second test user, who has an
email address, one owned edition (87) and one wished for (88), and removes
both afterwards.

| Test | Input | Assertions |
|------|-------|------------|
| `test_visitor_gets_the_user_without_the_email` | without a login: GET /api/users/:id, /api/editions/87/owners, /api/editions/87/owner/:id, /api/editions/88/wishlist | 200, the user's name is there, no `email` key or address |

---

## Collection Tests

### File: `test_collections.py` (12 tests)

Snapshot-based regression tests for anthology works and their
short stories, and magazine issues with their stories.
Each test verifies the API returns the correct set of stories —
including full author information — after migration 001
(EditionShortStory / StoryContributor).

#### Snapshots Used

| Snapshot | Endpoint | Description |
|----------|----------|-------------|
| `work_27.json` | GET /api/works/27 | Full work incl. stories field |
| `work_shorts_27.json` | GET /api/works/shorts/27 | 12 shorts, 1 author |
| `work_shorts_1378.json` | GET /api/works/shorts/1378 | 22 shorts, multi-author |
| `edition_shorts_1585.json` | GET /api/editions/1585/shorts | 22 shorts, multi-author |
| `issue_92.json` | GET /api/issues/92 | 16 stories, multi-author |

#### TestWorkCollection (3 tests)

Tests for `GET /api/works/{id}` stories field.

| Test | Parameters | Assertions |
|------|------------|------------|
| `test_work_27_stories_match_snapshot` | work_id=27, snapshot=work_27 | 12 stories, IDs/titles/authors match |
| `test_work_27_stories_have_required_fields` | work_id=27 | id, title, authors in every story |
| `test_work_27_stories_author_fields` | work_id=27 | id and name in every author |

#### TestWorkShortsEndpointCollections (2 tests)

Tests for `GET /api/works/shorts/{id}`.

| Test | Parameters | Assertions |
|------|------------|------------|
| `test_work_27_shorts_match_snapshot` | work_id=27, snapshot=work_shorts_27 | 12 shorts, authors match |
| `test_work_1378_shorts_match_snapshot` | work_id=1378, snapshot=work_shorts_1378 | 22 shorts, authors match |

#### TestEditionShortsCollections (3 tests)

Tests for `GET /api/editions/{id}/shorts`.

| Test | Parameters | Assertions |
|------|------------|------------|
| `test_edition_28_shorts_match_snapshot` | edition_id=28, snapshot=edition_shorts_28 | 12 shorts, authors match |
| `test_edition_1585_shorts_match_snapshot` | edition_id=1585, snapshot=edition_shorts_1585 | 22 shorts, authors match |
| `test_edition_1585_shorts_author_ids` | edition_id=1585 | short 3202 has author 368; short 1805 has author 3238 |

#### TestIssueCollection (4 tests)

Tests for `GET /api/issues/{id}` stories field.

| Test | Parameters | Assertions |
|------|------------|------------|
| `test_issue_92_stories_match_snapshot` | issue_id=92, snapshot=issue_92 | 16 stories, IDs/titles/authors match |
| `test_issue_92_stories_have_required_fields` | issue_id=92 | id, title, authors in every story |
| `test_issue_92_multi_author_story` | issue_id=92 | story 9132 has authors 3976 (Kuskelin) and 3889 (Vainikainen) |
| `test_issue_92_issue_metadata` | issue_id=92 | id=92, year=2017, number=1, editor 367 (Ranta) |

---

## Edition Contributor Tests

**File:** `tests/api/test_edition_contributors.py`
**Migration:** 002 (EditionContributor)

Tests for the `suomisf.editioncontributor` table that stores
edition-specific contributor roles (translator/2, editor/3,
cover artist/4, illustrator/5, chief editor/7) directly on
editions, without the Part table as an intermediary.

**Fixtures:**
- `admin_client`: API client logged in as admin
- `existing_person_id`: First Person in DB used as contributor
- `second_person_id`: Second Person in DB (different from first)
- `test_work_and_edition`: Creates a work+edition, yields
  `(work_id, edition_id)`, deletes work on teardown

**Helper functions:**
- `set_edition_contributors(client, edition_id, contributors)`:
  PUT /api/editions with updated contributors list
- `get_edition_contributions(client, edition_id)`:
  GET /api/editions/{id} → contributions list
- `get_edition_editors(client, edition_id)`:
  GET /api/editions/{id} → editors list
- `get_edition_translators(client, edition_id)`:
  GET /api/editions/{id} → translators list

### TestEditionContributorRoles (6 tests)

Tests that each edition role is written to `editioncontributor`
and returned correctly by the API.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_edition_contributor_translator` | role_id=2 | PUT 200; contributions has role_id=2 with correct person |
| `test_edition_contributor_editor` | role_id=3 | PUT 200; editors list includes person |
| `test_edition_contributor_cover_artist` | role_id=4 | PUT 200; contributions has role_id=4 |
| `test_edition_contributor_illustrator` | role_id=5 | PUT 200; contributions has role_id=5 |
| `test_edition_contributor_chief_editor` | role_id=7 | PUT 200; contributions has role_id=7 |
| `test_edition_contributor_translator_in_translators` | role_id=2 | PUT 200; translators list includes person |

### TestEditionContributorUpdate (2 tests)

Tests that PUT replaces existing contributor rows and that the
description field is persisted.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_edition_contributor_update_replaces` | First: existing_person translator; Second: second_person cover_artist | After second PUT: translator gone, cover_artist present |
| `test_edition_contributor_description_stored` | role_id=5, description='cover only' | description field returned unchanged |

### TestCopyEditionContributors (1 test)

Tests that `copy_edition()` copies EditionContributor rows.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_copy_edition_copies_contributors` | Original with translator+cover_artist | Copied edition contributions include both roles |

### TestAuthorNotInEditionContributor (1 test)

Tests that authors (role 1) are not stored in EditionContributor.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_edition_author_not_in_editioncontributor` | edition from fixture | editioncontributor has 0 rows with role_id=1 for edition |

### TestMigrationIntegrity (1 test)

Verifies that the migration SQL populated EditionContributor
correctly from the Contributor+Part data.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_migration_count_matches` | All editions in DB | ec_count >= distinct(edition_id, person_id, role_id) from source |

### TestEditionContributorRealPerson (3 tests)

Tests that `real_person_id` (pseudonym tracking) is stored and
returned via the API.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_edition_contributor_real_person_stored` | role_id=2, person=existing (pseudonym), real_person=second | editioncontributor.real_person_id == second_person_id |
| `test_edition_contributor_real_person_in_response` | role_id=2, real_person=second | contributions[0].real_person.id == second_person_id |
| `test_edition_contributor_real_person_null` | role_id=2, no real_person | contributions[0].real_person is None |

---

## Work Contributor Tests

**File:** `tests/api/test_work_contributors.py`

Tests for the `WorkContributor` table introduced by Migration 003.
Work contributors (author/1, editor/3, appears-in/6) are now stored
directly on the work, eliminating Part indirection and the duplicate
deduplication workaround in `get_work()`.

### TestWorkContributorRoles (4 tests)

Tests that each work-specific role is stored in WorkContributor
and returned in the contributions response.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_work_contributor_author` | role_id=1 | PUT 200; contributions has role_id=1 |
| `test_work_contributor_editor` | role_id=3 | PUT 200; contributions has role_id=3 |
| `test_work_contributor_subject` | role_id=6 | PUT 200; contributions has role_id=6 |
| `test_work_contributor_in_response` | role_id=1 | contributions is list with person/role/description keys |

### TestWorkContributorUpdate (2 tests)

Tests that PUT replaces existing contributor rows and that the
description field is persisted.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_work_contributor_update_replaces` | First: existing_person author; Second: second_person editor | After second PUT: author gone, editor present |
| `test_work_contributor_description_stored` | role_id=6, description='biography chapter' | description field returned unchanged |

### TestWorkContributorNoDuplicates (1 test)

Tests that WorkContributor rows contain no duplicates.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_work_no_duplicate_contributors` | role_id=1, existing_person_id | exactly 1 author entry in contributions |

### TestAuthorInWorkContributor (1 test)

Verifies that work authors (role 1) are stored in WorkContributor.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_author_in_workcontributor` | work from fixture, role_id=1 | workcontributor has exactly 1 row with role_id=1 |

### TestWorkMigrationIntegrity (1 test)

Verifies that the migration SQL populated WorkContributor correctly
from the Contributor+Part data.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_migration_count_matches` | All works in DB | wc_count >= distinct(work_id, person_id, role_id) from source |

### TestWorkContributorRealPerson (3 tests)

Tests that `real_person_id` (pseudonym tracking) is stored and
returned via the API.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_work_contributor_real_person_stored` | role_id=1, person=existing (pseudonym), real_person=second | workcontributor.real_person_id == second_person_id |
| `test_work_contributor_real_person_in_response` | role_id=1, real_person=second | contributions[0].real_person.id == second_person_id |
| `test_work_contributor_real_person_null` | role_id=1, no real_person | contributions[0].real_person is None |

---

## Edition Work Link Tests

**File:** `tests/api/test_edition_work_link.py`

Tests for Migration 004: the `work_id` column added directly to the
`edition` table, replacing the Part-table indirection for the
Work↔Edition relationship.

**Constants:**
- `KNOWN_WORK_ID = 1` — work present in the test DB snapshot
- `KNOWN_EDITION_ID = 1` — edition present in the test DB snapshot

**Helpers:**
- `create_test_edition(client, work_id, pubyear=2025)` — POST
  `/api/editions`, returns `edition_id`; accepts HTTP 200 or 201
- `delete_test_edition(client, edition_id)` — DELETE
  `/api/editions/{id}`

**Fixtures:**
- `admin_client` — API client logged in as admin
- `test_work` — creates and yields a work, cleans up after
- `test_edition` — creates and yields an edition for `test_work`,
  cleans up after

### TestEditionWorkIdColumn (2 tests)

Verify that `Edition.work_id` exists and is populated.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_edition_has_work_id_column` | edition_id=1 | edition has `work_id` attr; value is int |
| `test_most_editions_have_work_id` | all editions | NULL work_id count <= 8 (known orphans); KNOWN_EDITION_ID.work_id is not None |

### TestEditionWorkApiShape (3 tests)

Verify `GET /api/editions/{id}` returns `work` as a single object
(dict), not a list.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_get_edition_work_is_object` | edition_id=1 | status 200; `work` key present; `work` is dict |
| `test_get_edition_work_id_matches` | edition_id=1 | API `work.id` == DB `Edition.work_id` |
| `test_get_edition_work_endpoint` | edition_id=1 | `GET /api/editions/1/work` returns int |

### TestEditionWorkLinkMutations (3 tests)

Verify create, copy, and delete preserve `work_id`.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_create_edition_sets_work_id` | work_id=test_work | POST 200/201; DB edition.work_id == test_work |
| `test_copy_edition_preserves_work_id` | original from test_work | copy response 200; copy.work_id == original.work_id |
| `test_work_delete_removes_editions` | fresh work with one edition | After work DELETE 200: no editions with that work_id remain |

### TestWorkEditionsRelationship (2 tests)

Verify `GET /api/works/{id}` editions list via direct FK.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_get_work_includes_editions_list` | work_id=1 | status 200; `editions` is non-empty list |
| `test_work_editions_all_belong_to_work` | work_id=1 | all edition_ids in response have Edition.work_id == 1 in DB |

---

## People Alias Tests

**File:** `tests/api/test_people_aliases.py`

Tests for alias linking between persons: creating and linking alias
persons, verifying that works attributed to an alias appear on the real
person, and the `GET /api/filter/alias/<id>` endpoint.

**Fixtures:** `admin_client` (logged-in admin)

**Helpers:**
- `create_test_person(admin_client, name)` — POST /api/people
- `delete_test_person(admin_client, person_id)` — DELETE /api/people/{id}
- `link_alias(admin_client, real_id, real_name, alias_ids)` — PUT
  /api/people with `aliases` list

### TestPeopleAliases (4 tests)

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_alias_works_appear_on_real_person` | Create real+alias persons; link; add work to alias | GET real person; work_id present in `works` list |
| `test_aliases_field_lists_alias_person` | Create real+alias persons; link | GET real person; alias_id present in `aliases` list |
| `test_filter_alias_endpoint_returns_alias` | Create real+alias persons; link | GET /api/filter/alias/{real_id}; alias_id in returned list |
| `test_unlink_alias_removes_from_aliases_field` | Create real+alias persons; link then unlink | GET real person; alias_id absent from `aliases` list |

### TestPersonRealNames (4 tests)

Tests for `GET /api/people/<person_id>/real-names` which returns
the real people behind a pseudonym/alias person.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_real_names_returns_real_person` | Create real+alias; link alias to real | GET alias/real-names returns real_id in list |
| `test_real_names_response_has_id_and_name` | Create real+alias; link | Each item in response has `id` and `name` keys |
| `test_real_names_empty_for_non_alias` | Create person with no alias links | GET person/real-names returns empty list |
| `test_real_names_invalid_id` | person_id="abc" | Returns 400 |

---

## Person Image Tests

**File:** `tests/api/test_person_images.py`

Tests for adding images to persons via
`POST /api/person/<personid>/images`, and for the candidates from
Wikimedia Commons, `GET /api/person/<personid>/images`.

**Fixtures:** `admin_client` (logged-in admin), `api_client`
(unauthenticated)

**Test data:**
- `EXISTING_PERSON_ID = 1`
- `NONEXISTENT_PERSON_ID = 999999999`
- `IMAGE_SRC = 'https://example.com/image.jpg'`
- `IMAGE_ATTR = 'Example attribution'`
- `IMAGE_LICENSE = 'CC BY 4.0'`

### TestPersonImageAdd (8 tests)

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_add_image_returns_201` | person_id=1, src, attr, license | status 201 |
| `test_add_image_returns_new_id` | person_id=1, src only | status 201; response is positive integer |
| `test_add_image_optional_fields_omitted` | person_id=1, src only (no attr/license) | status 201 |
| `test_add_multiple_images_same_person` | person_id=1, two different src values | both 201; returned ids are distinct |
| `test_add_image_missing_src_returns_400` | person_id=1, attr only | status 400 |
| `test_add_image_nonexistent_person_returns_400` | person_id=999999999, src | status 400 |
| `test_add_image_invalid_person_id_returns_400` | person_id='notanid', src | status 400 |
| `test_add_image_requires_auth` | unauthenticated, person_id=1, src | status 401 or 403 |

### TestPersonImagesFromWikimedia (3 tests)

Wikimedia is not asked. Fixture `image_search` puts an `ImageSearch`
in place of `find_person_images` through `patch_in_route_modules`
(`tests/support/stubs.py`): a coroutine that answers with one
hand-made image and remembers the person id and limit it was asked
with (`asked`). `WIKIMEDIA_IMAGE` is what the route answers for that
image: `url`, `description_url`, `credit`, `license`, `score`,
`dimensions`, `scoring`. Client: `client`.

| Test | Parameters | Assertions |
|------|-----------|------------|
| `test_person_images_from_wikimedia` | person_id=1, `?limit=5` | status 200; body `[WIKIMEDIA_IMAGE]`; the search was asked once, for person 1 with limit 5 |
| `test_limit_is_20_when_not_given` | person_id=1, no `limit` | status 200; asked with limit 20 |
| `test_limit_that_is_no_number_is_ignored` | person_id=1, `?limit=abc` | status 200 and the same body; asked with limit 20 (the error is logged, not answered) |

---

## Kirjasampo Tag Fetch Tests

**File:** `tests/api/test_kirjasampo.py`
**Endpoint:** `GET /api/kirjasampo/tags`
**Authentication:** None required.

External HTTP calls to kirjasampo.fi are mocked via
`unittest.mock.patch` — no network access is needed.

**Fixtures / helpers:**
- `VALID_URL` — `https://www.kirjasampo.fi/fi/kulsa/kauno%3Aateos_11973`
- `MINIMAL_HTML` — byte string with two `kulsa-field` sections
  ("Kirjallisuudenlaji" with two tags, "Aiheet ja teemat" with one tag)
- `_make_mock_response(content, status_code)` — returns a mock
  `requests.Response` with `.content` and `.status_code` set.

### TestKirjasampoTagsSuccess (5 tests)

| Test | Parameters | Mock | Assertions |
|------|-----------|------|------------|
| `test_returns_200_for_valid_url` | url=VALID_URL | kirjasampo returns MINIMAL_HTML | status 200 |
| `test_returns_dict_with_section_keys` | url=VALID_URL | kirjasampo returns MINIMAL_HTML | status 200; response is dict; contains "Kirjallisuudenlaji" and "Aiheet ja teemat" |
| `test_section_values_are_lists_of_strings` | url=VALID_URL | kirjasampo returns MINIMAL_HTML | every value is a list of strings |
| `test_tag_values_are_correct` | url=VALID_URL | kirjasampo returns MINIMAL_HTML | "maaginen realismi" and "kehitysromaanit" in Kirjallisuudenlaji; "identiteetti" in Aiheet ja teemat |
| `test_sections_without_links_are_omitted` | url=VALID_URL | HTML with one empty and one populated section | empty section absent; populated section present |

### TestKirjasampoTagsErrors (8 tests)

| Test | Parameters | Mock | Assertions |
|------|-----------|------|------------|
| `test_missing_url_returns_400` | no url param | — | status 400 |
| `test_empty_url_returns_400` | url= (empty) | — | status 400 |
| `test_non_kirjasampo_url_returns_400` | url=https://example.com/page | — | status 400 |
| `test_invalid_url_scheme_returns_400` | url=ftp://www.kirjasampo.fi/… | — | status 400 |
| `test_plaintext_non_url_returns_400` | url=not-a-url | — | status 400 |
| `test_remote_error_returns_500` | url=VALID_URL | requests.get raises RequestException | status 500 |
| `test_upstream_404_returns_500` | url=VALID_URL | kirjasampo returns status 404 | status 500 |
| `test_page_with_no_tags_returns_404` | url=VALID_URL | HTML with no kulsa-field sections | status 404 |

---

## Kirjasampo Tag Import Tests

**File:** `tests/api/test_kirjasampo.py`
**Endpoints:**
- `POST /api/work/<work_id>/tags/import` — Admin JWT required.
- `GET /api/tags/import/mappings` — Admin JWT required.

**Fixtures:**
- `admin_client` — `api_client` logged in as Test Admin.
- `test_work` — Creates a fresh work before the test; deletes it after.
- `_post_import(client, work_id, items)` — Helper that POSTs the items
  list to the import endpoint.
- `_create_tag(admin_client, name)` — Creates a tag via the API and
  returns its id.

### TestWorkTagImportSuccess (11 tests)

| Test | Setup | Items sent | Assertions |
|------|-------|-----------|------------|
| `test_add_action_returns_200` | fresh work | action=add | status 200 |
| `test_add_action_creates_tag_and_reports_added` | fresh work | new name, action=add | status=added; tag_id is int |
| `test_add_action_reuses_existing_tag` | create tag, fresh work | same name, action=add | tag_id == created tag; status=added |
| `test_already_present_not_duplicated` | import tag once | same name, action=add again | status=already_present |
| `test_replace_action_uses_mapped_tag` | create tag, fresh work | action=replace with tag id | effective_action=replace; tag_id matches; status=added |
| `test_omit_action_skips_tag` | fresh work | action=omit | effective_action=omit; tag_id=null; status=omitted |
| `test_null_action_defaults_to_add` | fresh work | action=null (unknown name) | effective_action=add; status=added |
| `test_auto_resolves_omit_from_mapping` | omit stored, fresh work | action=null | effective_action=omit; status=omitted |
| `test_auto_resolves_replace_from_mapping` | replace stored, second work | action=null | effective_action=replace; tag_id matches stored |
| `test_add_clears_omit_mapping` | omit stored | action=add for same name | status=added; second work auto-resolves to add |
| `test_multiple_items_processed` | fresh work | two items: add + omit | len(results)==2; correct statuses per name |

### TestWorkTagImportErrors (7 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_nonexistent_work_returns_400` | work_id=999999999 | status 400 |
| `test_empty_body_returns_400` | data=None | status 400 |
| `test_non_array_json_returns_400` | JSON dict (not array) | status 400 |
| `test_replace_without_id_returns_error_item` | action=replace, id=null | status 200; result status=error |
| `test_replace_nonexistent_id_returns_error_item` | action=replace, id=999999999 | status 200; result status=error |
| `test_invalid_action_returns_error_item` | action="invalidaction" | status 200; result status=error |
| `test_requires_admin_auth` | unauthenticated, work_id=1 | status 401 or 403 |

### TestGetImportMappings (5 tests)

| Test | Setup | Assertions |
|------|-------|------------|
| `test_returns_200_for_admin` | — | status 200 |
| `test_response_has_replace_and_omit_keys` | — | response has "replace" (list) and "omit" (list) keys |
| `test_replace_entries_have_required_fields` | store a replace mapping | entry has name, tag_id, tag_name |
| `test_omit_entries_appear_in_mapping` | store an omit | name appears in omit list |
| `test_requires_admin_auth` | unauthenticated | status 401 or 403 |

### TestWorkKirjasampoLinkAdd (10 tests)

`POST /api/work/<work_id>/kirjasampo/link` with `{"link": ...}`; adds a
Kirjasampo link to a work that has none (used by the tag import dialog).

**Fixtures / helpers:** `unlinked_work` — `created_work`, its links
deleted in teardown; `linked_work` — work with `VALID_URL` as its
Kirjasampo link; `_link_url(work_id)`; `_work_links(client, work_id)` —
links from `GET /api/works/<id>`.

| Test | Input | Assertions |
|------|-------|------------|
| `test_adds_link_and_preview_uses_it` | `VALID_URL` with surrounding spaces; preview mocked with `PREVIEW_HTML` | status 201; work's only link is `VALID_URL` with description "Kirjasampo"; preview status 200 and fetches `VALID_URL` |
| `test_logs_the_change` | `VALID_URL` | status 201; a `Log` row for table "Teos", the work, field "Linkit" |
| `test_non_kirjasampo_address_returns_400` | parametrized: example.com, ftp scheme, "not a url", "" | status 400; work has no links |
| `test_work_with_link_returns_400` | `linked_work`, another kirjasampo.fi address | status 400; work still has one link |
| `test_missing_link_returns_400` | `{}` | status 400 |
| `test_nonexistent_work_returns_400` | work_id=999999999 | status 400 |
| `test_requires_admin_auth` | unauthenticated, work_id=1 | status 401 or 403 |

---

## Kirjasampo Check Tests

**Files:** `tests/test_kirjasampo_check.py` (pure: parsers, matching,
pacing) and `tests/api/test_kirjasampo_check.py` (runner and API, test
DB). Pages are captures in `tests/fixtures/kirjasampo/`: `search_person.html`
(search "Jarkko Laulumaa"), `search_title.html` (search "Kadotuksen aika"),
`search_empty.html` (no hits), `person_page.html` (Rinneoja's page, 17
works), `person_page_found.html` (Laulumaa's page). No network.

**Test data (golden):** Laulumaa, Jarkko (8075, no Kirjasampo link) wrote
the tagged "Kadotuksen aika" (7270); Rinneoja, Jasu (3771, has a link)
wrote the tagged "Verenperintö" (7345); "Salaperäisiä tarinoita" (6286) is
tagged and has no author.

**Fixtures / helpers:** `FakeFetch` serves pages by URL (unknown URL →
empty search; `fail` raises `FetchError`; `on_call` hook); `FakePacer`
counts waits; `_new_check(person_ids, work_ids)` uses `create_check`;
`clean` (autouse) deletes the checks and Laulumaa's Kirjasampo links.

| Test | Input | Assertions |
|------|-------|------------|
| `test_search_url_quotes_the_words` | "Jarkko Laulumaa", "Yumeno Kyūsaku" | percent-encoded search URL |
| `test_search_page_gives_people_and_works` | `search_person.html` | one person (name, absolute URL), one work |
| `test_search_works_come_from_every_work_group` | `search_title.html` | works from novels, poem and story collections; people kept apart |
| `test_search_with_no_hits_is_empty` | `search_empty.html` | no people, no works |
| `test_person_page_lists_the_works` | `person_page.html` | 17 works incl. a story; first title and URL; no "Verenperintö" |
| `test_titles_match_ignores_case_quotes_and_a_missing_subtitle` | title pairs | case, quotes, subtitle; different titles and empty don't match |
| `test_person_search_words_are_first_name_first` | name/alt name | "First Last"; a one-part name as is |
| `test_person_name_matches_only_the_same_name` | Kirjasampo names | same name or turned-around alt name; longer name and other people don't match |
| `test_pacer_waits_a_minute_between_calls` | fake clock | first call at once, 55 s wait after a 5 s call, none after 90 s |
| `test_only_www_kirjasampo_links_are_read` | person links | a www.kirjasampo.fi page (trimmed) is read; look-alike hosts and other hosts are not |
| `test_person_found_by_search_is_linked_and_their_work_found` | Laulumaa, Rinneoja, work 6286 | check done 3/3; one finding (7270, not title only); Laulumaa's link saved as "Kirjasampo", logged with the admin's id; Rinneoja's page read without a search; 4 calls, 4 pacer waits |
| `test_person_not_in_kirjasampo_saves_nothing` | empty search | item note "ei Kirjasammossa"; no finding, no link |
| `test_person_hit_on_another_host_is_not_saved_or_fetched` | search page whose person link points to another host | treated as not found: no link saved, the page not fetched |
| `test_work_without_author_is_found_by_title_only` | hand-made search page with the title | finding marked title only |
| `test_failed_call_fails_the_item_and_the_run_goes_on` | Laulumaa's search fails | item failed with the error; Rinneoja done; check done |
| `test_stop_ends_the_run_before_the_next_call` | check stopped after the 1st call | status stopped; 1 call; later items pending |
| `test_a_restarted_run_does_only_the_pending_items` | Laulumaa done already | only Rinneoja's page fetched; check done 2 |
| `test_runner_needs_the_lock` | lock 7301004 held by another connection | `run_worker` False and no calls; after unlock True |
| `test_status_and_start_are_admin_only` | no login; user | GET 401; GET/POST/stop 403 |
| `test_status_without_any_check` | no checks | running false, latest and last_finished null; to_check counts equal the tagged works, their authors and the authorless ones (SQL) |
| `test_to_check_matches_the_items_of_a_started_check` | start after reading to_check | the check's total is authors + works without an author |
| `test_start_builds_items_and_refuses_a_second_start` | admin, runner thread patched | 201; runner spawned once; running; started_by; items = authors + authorless tagged works; second start 409 |
| `test_stop` | admin | stop with none running 409; after start 200, status stopped, it is last_finished |
| `test_status_lists_findings_and_linked_people` | a finished run | finding with work, URL, title, flags; people_linked; last_finished count 1 |
| `test_apply_links_the_work_and_removes_the_tag` | finding for Kadotuksen aika | 200 linked+untagged; link and tag change logged as the admin; status then linked, not tagged |
| `test_apply_twice_changes_nothing_more` | applied finding | second call 200 with nothing done, one link |
| `test_apply_keeps_an_existing_kirjasampo_link` | work already has another Kirjasampo link | link kept, only the tag removed |
| `test_apply_is_admin_only_and_needs_a_finding` | no token, user, unknown id | 401, 403, 404; work unchanged |

---

## Change Log Tests

**File:** `tests/api/test_change_log.py`

Each test makes a change through the API and checks the change log
(`suomisf.log`) rows written since it started, or the work change history
`GET /api/work/<id>/changes`. Everything a test creates is removed.

**Fixtures / helpers:** `admin_client`; `watch()` — a `LogWatch` whose
`rows()` are the log rows written after it was created and whose
`find(table, action, field, table_id)` also checks the user and date;
`_new_work(client)` — creates a work (title `Lokitesti`, pubyear 2099,
with a first edition); `new_tags` — deletes tags named `Lokitesti a/b`;
`_history(client, work_id, field)` — history rows with that `field`.

This section documents the delete trace and the change history tests;
the file's earlier logging tests (publishers, series, people, tags,
works) are not yet listed here. Each of them finds its rows with
`find()`, so each also pins that a change is logged under the id of
the user who made it (`admin_id`: Test Admin's id, read from the
database).

### Deleting a change (1 test)

| Test | Input | Assertions |
|------|-------|------------|
| `test_change_delete_leaves_trace` | a new work's `misc` is changed (a "Muuta" log row), then `DELETE /api/changes/<id>` of that row as Test Admin, twice; fixtures `admin_client`, `watch`, `admin_id`, `caplog` | 200; exactly one warning "Change log row deleted" in the server log, and it names the deleter (`deleted by user <admin_id>: `), the row (`id=`), the work (`table_id=`) and `field=Muuta`; the second delete answers 404 |

### Unchanged saves and change history (5 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_unchanged_save_logs_nothing` | PUT the work's first edition back unchanged; PUT `language` id 1 twice | no log rows for the edition save or the second language save (Kieli, Painosnro and Kustantajan sarja were logged on every save) |
| `test_history_derives_new_values` | set `subtitle` to "Eka", then "Toka" | Alaotsikko rows newest first: ("Eka" → "Toka", source `current`), (initial subtitle → "Eka", source `next`); `target` "Teos" |
| `test_history_undoes_tag_events` | PUT tags [a], then `PUT /api/work/<id>/tags/<b>` | newest row is the event `Lisätty: Lokitesti b` with `new_value` null; the list change before it has new value `Lokitesti a` (the event undone) |
| `test_history_aliases_and_edition_target` | insert a Painos log row with the old field name `Sivumäärä` | row's `field` is `Sivuja` and `target` is "<editionnum>. painos (2099)" |
| `test_history_hides_editor_email` | unauthenticated GET of the history | every `user` has only `id` and `name` |

### Saved lists and references

| Test | Input | Assertions |
|------|-------|------------|
| `test_edition_last_contributor_removed` | save a new edition with one translator, then with `contributors` [], twice | translator gone; Tekijät logged with the old name (it answered 200 without saving); nothing logged the second time |
| `test_edition_new_person_logs_old_contributors` | replace the translator with a person typed as a new name | Tekijät's old value is the old translator (it was the new one) |
| `test_bookseries_parent` | create a series with `partof` an existing series' name; save `partof` null, "", {id}, an unknown name with "id" in it, an unknown id, an id that is not a number | name found; null and "" remove the parent, {id} sets it, each logged as Kuuluu sarjaan; unknown ones 400, nothing saved, logged or created |
| `test_dust_jacket_labels` | save `dustcover` 3, 2, 1 | old values Ei tietoa, Kyllä, Ei; the history's new values Kyllä, Ei, Ei tietoa (yes and no were swapped) |
| `test_migration_068_swaps_dust_jacket_rows_once` | log rows from before and after 2024-04-28, migration 068 run twice, rolled back | only Kansipaperi's Kyllä and Ei written after the date are swapped, once |
| `test_person_nationality_logged_only_when_changed` | save `nationality` unchanged (as answered, {id}, typed name), then null and "", each twice | Kansallisuus logged only when it changes (it was on every save); a typed existing name adds no country; null removes it (it answered 500) |
| `test_story_genres_and_tags_logged_by_name` | change a story's genres and tags, then save them unchanged | old value is the old names, comma-separated (it was the ids of the change run together); nothing logged when unchanged |
| `test_issue_log_names_and_unchanged_save` | save a new issue with "" for its missing texts, then change every field | nothing logged; then one row per field with the form's Finnish name and the old value |

---

## Contributor Saves (test_editor_saves.py)

**File:** `tests/api/test_editor_saves.py`

The file saves works, editions, awards and stories the way the admin forms do.
This section documents its contributor tests; the earlier ones are not yet
listed here.

**Fixtures / helpers:** `work_with_edition` — a new work with its first
edition; `contributed` — runs a test for a work, an edition, a story and an
issue; `_twice(role, notes, person)` — one contributor row per note, all for
the same person and role.

| Test | Input | Assertions |
|------|-------|------------|
| `test_same_person_twice_is_refused` (×4) | PUT the same person and role with two notes, both picked or one typed by name | 400 with the person's name; contributors unchanged (it answered 500) |
| `test_same_contributor_row_twice_is_saved_once` (×4) | PUT two equal rows | 200, one contributor |
| `test_new_record_with_same_person_twice_is_refused` | POST a work, an edition, a story and an issue with such rows | 400, nothing created |
| `test_new_edition_given_the_works_editor` | POST an edition with the work's own editor and a note | 201, the editor once, with the note |
| `test_typed_people_in_contributors` | PUT a typed new name with "id" in it, then a typed name before a picked person; POST an edition with typed names | all saved (the first two answered 500, the new edition dropped typed names) |

---

## Work Similarity Tests

`tests/test_work_similarity.py` tests `scripts/work_similarity.py` (see
`docs/work-similarity-plan.md`). Most tests build a few works by hand and
call `compute_lists`; the last four run against the test database
inside a transaction that is rolled back.

**Helpers:** `W(id, tags, genres, year, words, ...)` — a `Work` with tags
as `{type: [ids]}`, genre SF, year 2000 and a 30-word description by
default; `lists(works, **config)` — the computed lists with config
changes; `rec(result, source, target)`; `unit(*values)` — a unit
vector; `conn` — a test-database connection with the stored lists, run
record and description vectors emptied. No embedding model is loaded:
description tests pass vectors or a fake `embed` function.

### Rules (30 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_word_count_strips_html` | `<p>yksi<br/>kaksi&nbsp;kolme</p>`, None | 3, 0 |
| `test_eligibility_needs_description_and_three_tags` | 3 tags / 2 tags / 19 words | eligible only with 20+ words and 3+ tags |
| `test_ineligible_works_are_neither_sources_nor_targets` | 3 alike works, one with 5 words | the short one has no list and is in none |
| `test_a_described_work_with_few_tags_gets_a_list_but_isnt_recommended` | a work with a description and one tag, its vector the same as work 1's; a work with 5 words | the one-tag work gets a list (work 1) but is in no list; the short one gets none; without descriptions the one-tag work gets no list |
| `test_rarity` | df = n, df = 0, huge n; no cap | 1.0, 1 + ln(n+1), capped at 4; uncapped keeps rising |
| `test_year_similarity_halves_every_30_years` | same year, 30 years apart | 1.0, 0.5 |
| `test_base_genres_fold_age_groups_and_drop_non_content` | Nuorten fantasia, Lasten SF, Kokoelma | {Fantasia, SF} |
| `test_series_root_follows_parents` | series 3 → 2 → 1 | root 1; None stays None |
| `test_weighted_jaccard_uses_rarity` | Alagenre {1,2,3} vs {1,2,4}, a third work; Jaccard, unique tags kept, cap 4 | per-type score = shared rarity / union rarity |
| `test_cosine_uses_rarity_and_ignores_unique_tags` | the same works with the default cosine | with unique tags kept: shared weight² / (shared + own weight²); by default tags 3 and 4 (one work each) are left out and the score is 1.0 |
| `test_a_shared_subgenre_counts_by_its_rarity` | subgenre 1 on six works, 2 on two (one each) | a shared 2 scores 1.0, a shared 1 its rarity weight / the weight of a tag on two works; with `rarity_scaled_types=()` both 1.0 |
| `test_cosine_does_not_penalise_a_richly_tagged_work` | work 1 has 23 Aihe tags, work 2 the same three of them | cosine more than twice the Jaccard value |
| `test_a_tag_type_on_one_side_counts_by_its_one_sided_weight` | b lacks the Tyyli tag a has (unique tags kept) | weight 0: T = 1 and Tyyli not counted; 1: T = 0.30 / 0.55; 0.5: T = 0.30 / (0.30 + 0.125), Tyyli 0; coverage lower at 0.5 than at 1 |
| `test_weights_renormalise_over_available_signals` | b has no genre, 30 years apart | G None, S = (w_T·T + w_Y·Y) / (w_T + w_Y) with the configured weights |
| `test_tag_score_is_rescaled_like_the_description` | twelve works on a chain of overlapping Alagenre tags | the best T is 1.0 after rescaling while the best `T_raw` is below 1; a pair's `T_raw` equals its T with `rescale_tags=False` and is below its rescaled T |
| `test_weighted_parts_add_up_to_s_and_t` | eight works with overlapping tags and different years | in every stored item the signal shares add up to S, the tag-type shares to the tags' share, the year's share is its weight × value / available weights; multiplier 1; each reason's contribution is its tag type's share, biggest first |
| `test_era_and_actor_tags_alone_are_not_enough` | only Aika and Toimija shared | no recommendation |
| `test_two_shared_general_tags_are_enough_one_is_not` | 2 vs 1 shared Aihe tags of 10 (unique tags kept) | recommended vs not |
| `test_a_shared_style_tag_is_enough` | one shared Tyyli tag | recommended |
| `test_works_sharing_an_omnibus_are_left_out` | works 1, 2 in omnibus 9 | only the unrelated work 3 for work 1 |
| `test_non_fiction_only_with_non_fiction` | Tietokirja, Romaani, Tietokirja | only the other Tietokirja |
| `test_childrens_books_only_with_childrens_books` | Lasten fantasia, Fantasia, Lasten fantasia | children's book only with the other; never for the adult one |
| `test_young_adult_and_adult_get_half_the_score` | Fantasia source, Nuorten fantasia and Fantasia candidates | adult first, young adult at half the score |
| `test_same_series_is_penalised_and_capped` | two same-series exact matches, one weaker outsider (rarity scaling and rescaling off) | outsider first, then one same-series work |
| `test_one_work_per_other_series_and_two_per_author` | two in series 5, three by author 50 | [2, 4, 5]: one of the series, two by the author |
| `test_reasons_strongest_type_first` | shared Alagenre and Aihe tags, both full matches | Aihe reason first (weight 0.35 vs 0.30); tags listed |
| `test_embed_missing_embeds_only_new_and_changed_texts` | one stored text unchanged, one changed, one new; then `rebuild` | only the changed and new are embedded and returned for storing; `rebuild` embeds all three |
| `test_description_scale_median_pair_is_zero` | ten vectors on an arc | D 0 for the median pair and below, 1 for the closest |
| `test_similar_description_alone_is_enough_and_is_a_reason` | no shared tags, works 1 and 2 with the same vector | 2 recommended for 1 with D 1.0 and the single reason `description`, its contribution the description's share of S |
| `test_without_vectors_d_is_unavailable` | no description model | D is None |
| `test_plan_changes_rewrites_only_changed_lists` | stored lists equal / an extra source / an old version | nothing rewritten, extra removed; old version rewritten |

### Against the test database (4 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_run_stores_lists_and_a_rerun_changes_nothing` | full run and `apply` | stored targets in rank order from 1; run record has the input hash; a reload hashes the same and plans no rewrites |
| `test_lista_tags_are_not_loaded_and_pseudonyms_count_as_the_person` | a Lista tag on a work | the tag isn't loaded; a pseudonym's work lists the real person as author |
| `test_vectors_are_stored_and_read_back` | store vectors for a work and for a missing work id | only the existing work's vector is stored, with its hash, and reads back equal |
| `test_lists_are_written_in_batches_without_deleted_works` | `apply` with a batch size of 2; one target and one source missing from `work` | rows are written over several statements; rows with a missing work are left out; rank, score, signals, reasons and version are stored as given |
| `test_single_work_update_leaves_the_run_record` | `only={id}` update | only that list computed; no run record written |
| `test_no_database_gives_a_short_message` | `--prod` with the database URL on a port nothing listens on | exit 3; one line naming the host and port and a hint about the SSH tunnel, no traceback |
| `test_a_second_run_stops_while_one_is_going` | the run's advisory lock held by another connection | `main()` exits 0 with "another run is going" and computes nothing |

The same two tests are in `tests/test_tag_similarity.py` for the tag job.

Also in `tests/test_tag_similarity.py`:

| Test | Input | Assertions |
|------|-------|------------|
| `test_rerun_writes_only_changed_pairs` | a rerun with nothing new; then one pair's `shared` made stale | the first rerun adds, updates and removes nothing and leaves every `updated` time; the second writes only the stale pair, with the right count |

---

## Similar Works API Tests

`tests/api/test_work_similarity_api.py` tests `GET /api/works/{id}/similar`
with list rows the test writes itself; the job that computes the lists is
tested in `tests/test_work_similarity.py`.

**Fixture:** `similar_rows` — for a source work (the first work without a
cover), writes two rows: rank 1 a work with a cover, with reasons Aika,
Alagenre and description; rank 2 another work, with an Aika reason and a
reason whose only tag doesn't exist. Yields (source, best, second, tag id,
tag name) and removes the rows.

### TestWorkSimilar (6 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_list_in_rank_order_with_reasons_and_cover` | GET the source's list | works in rank order; title and cover (`image_src`, `thumb_src`); the best work's reasons are Alagenre (with the tag's id and name) then description (no tags), Aika dropped as a stronger reason exists; the second's only reason is Aika, the deleted tag's reason dropped; `score` and the stored `signals` are passed on |
| `test_limit` | `?limit=1` | only the best work |
| `test_work_without_list_gives_empty_list` | work 999999999 | 200 with `[]` |
| `test_invalid_id_or_limit` (×3) | id `abc`, `limit=0`, `limit=x` | 400 |


---

## User Data Tests (`tests/api/test_user_data.py`)

Users' own data: ownership, read status, wishlist and prices. Only the
per-work ownership tests are described here so far.

**Fixture:** `edition_work_id` — the work that `EDITION_ID` (86) belongs to
(not `WORK_ID`).

### Per-work ownership (3 tests)

`GET /api/user/<user_id>/work/<work_id>/ownership` gives the user's
condition for every printing they own in a work, keyed by edition id, so
the new work page makes one request instead of one per printing.

| Test | Input | Assertions |
|------|-------|------------|
| `test_work_ownership_lists_conditions_of_owned_printings` | Test User owns `EDITION_ID` (condition 2) | before: the edition isn't listed; after: its `condition` and `description` equal `GET /api/editions/<id>/owner/<user>` |
| `test_work_ownership_wishlist_is_not_ownership` | the edition is on the wishlist | not listed |
| `test_work_ownership_needs_the_user_or_an_admin` | no token; admin token | 401; 200 |

## Work Cover Tests

**File:** `tests/api/test_work_cover.py`

An admin picks which of the work's covers the work page shows
(`PUT /api/works/<id>/cover`, body `{"image_id": <id> | null}`);
`GET /api/works/<id>` returns it as `cover_image_id`.

**Fixtures:** `admin_client` (logged in as Test Admin); `covers` — the
first work in the test data with at least two edition images (its id and
image ids) and an image of another work. Teardown sets the work's
`cover_image_id` back to NULL.

### TestWorkCover (7 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_default_is_null` | GET the work | `cover_image_id` is null |
| `test_admin_sets_and_clears_the_cover` | PUT the second image, then null | 200 each; GET returns the image id, then null |
| `test_change_is_logged` | PUT the second image | a `log` row for the work: action Päivitys, field Pääkuva, old value "oletus" |
| `test_cover_of_another_work_is_rejected` | PUT another work's image | 400; the choice stays null |
| `test_unknown_image_and_work` | image 999999999; work 999999999 | 400; 404 |
| `test_bad_input` | `{}`, `"x"`, `true`, work id `abc` | 400 each |
| `test_only_admins` | no token; Test User | 401; 401 or 403; the choice stays null |

## Book Index Tests

**File:** `tests/api/test_bookindex.py`

The paged book index for the new book index page (`GET /api/bookindex`). Expected totals and orders come from SQL on the
test database, so the tests follow the data. `LE_GUIN_WORK` = 3984 (*Pimeyden vasen käsi*).

### TestBookIndexPaging (7 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_no_filters_lists_every_work_one_page_at_a_time` | no parameters; page 2 | total = every work; page 1, 50 rows; page 2 shares no ids with page 1 |
| `test_rows_per_page` | rows 100, 200 | that many works |
| `test_last_page_is_partial_and_past_it_is_empty` | last page; one past it | the remainder; an empty list |
| `test_row_payload` | author Le Guin, title Pimeyden | title, original, year, type, 3 printings, first edition WSOY 1976, author, SF, Hain-sarja, no `cover` field |
| `test_row_has_what_the_old_list_showed` | author Le Guin | translator Kalevi Nyytäjä; first edition id and its publisher's series Sci-fi -sarja; printings 1976, 1986, 1992 with editionnum 1–3, none owned or wishlisted for a visitor; subtitle; no real writers; series without a parent |
| `test_each_printing_has_its_own_translators_and_publisher` | author Stoker, title Kammoittava (`STOKER_WORK` = 1332) | 1. laitos Risto Kalliomaa, 2. laitos Jarkko Laine (Otava), 3. laitos Ari Sainio and Johan Werkmäster; printings ordered by laitos (the 2017 3. laitos last); every printing has `title`, `translators`, `publisher`, `pubseries` |
| `test_real_writers_behind_a_shared_pen_name` | the first work whose writer has a `real_person` | `real_authors` lists them with id, name, alt_name |

### TestBookIndexOwnMarks (3 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_owned_and_wishlisted_for_the_user_only` | Test User gets `userbook` rows: 1st printing condition 1, 2nd condition 6 (removed afterwards) | visitor: no marks; Test User: first owned, second wishlisted |
| `test_a_bad_token_is_treated_as_a_visitor` | `Authorization: Bearer not-a-token` | 200 |
| `test_an_expired_token_asks_for_a_new_one` | an access token that expired 10 s ago | 401 with "Token has expired", so the frontend renews it (a visitor's answer had hidden the user's marks) |

### TestBookIndexFilters (10 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_author_prefix_on_name_or_alt_name` | author `Le Guin` | total = writers (or the real person) whose name or alt name starts with it |
| `test_title_and_original_title` | title `vasen`; orig_title `Left Hand` | work 3984 found |
| `test_author_initial` | initial `L` | total = works whose author string starts with L; every row does |
| `test_finnish_initials` | initial `Ä` | every row's author starts with Ä |
| `test_types_several` | type `2,6` | total = works of type 2 or 6 |
| `test_genres_several_by_abbreviation` | genre `K,Utopia` | total = works in either; every row has one |
| `test_original_year_range` | 1960–1969 | total and every row's year |
| `test_printing_year_range_any_printing` | printyear_min 2020 | total = works with any printing from 2020 |
| `test_nationality` | Le Guin's country; an unknown id | results; none |
| `test_filters_combine` | Le Guin, type 1, SF | every row a novel with SF |

### TestBookIndexSorting (3 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_default_is_author_then_title` | initial K | the first 50 ids equal `ORDER BY author_str, title, id` (the database's collation) |
| `test_title` | Le Guin, sort title | first id equals SQL by title |
| `test_year_oldest_and_newest_first_with_empty_years_last` | sort year; newest; the last page of newest | ascending; descending; a work without a year last |

### TestBookIndexErrors (1 test)

| Test | Input | Assertions |
|------|-------|------------|
| `test_bad_parameters` | rows 7, page 0 or x, sort random, non-numeric years, type or nationality, initial LL | 400 each |

### TestBookIndexTag (3 tests)

The tag page's works list. `KYBERPUNK` = 303.

| Test | Input | Assertions |
|------|-------|------------|
| `test_tag` | tag 303, rows 200 | total and ids = the tag's `worktag` rows; no `matched_tags`; the stats total agrees |
| `test_with_similar_tags_each_row_says_which` | tag 303, tag_similar 1 | total = works with the tag or a similar one (`tag_similar` status new); each row's `matched_tags` are among them, the tag first when present; some work comes only from a similar tag |
| `test_bad_tag` | tag x | 400 |

### TestBookIndexStats (6 tests)

`GET /api/bookindex/stats`, the statistics for a whole search.

| Test | Input | Assertions |
|------|-------|------------|
| `test_total_follows_the_filters` | none; Le Guin; type 4; genre K,Utopia; initial L with printyear_min 2000 | total equals `GET /api/bookindex`'s for the same filters |
| `test_genres_count_works_most_first` | author Le Guin | SF's count = SQL count of Le Guin's works in SF; names present; counts descending |
| `test_tags_count_works_most_first` | type 4 | the top tag's count = SQL; counts descending; `tag_count` = distinct tags of type-4 works |
| `test_nothing_found` | author zzzzzz | total 0, empty lists, `tag_count` 0 |
| `test_at_most_fifty_tags_and_how_many_in_all` | no filters | 50 tags; `tag_count` = distinct tags in `worktag` (> 50) |
| `test_paging_and_sort_are_ignored_but_still_checked` | page 3, rows 200, sort title; type a, initial LL, origyear_min x | the unfiltered total; 400 for each bad filter |

---

## Publisher Index Tests

**File:** `tests/api/test_publisherindex.py`

The light publisher list for the new publisher list page (`GET /api/publisherindex`). Expected values come from SQL on the test
database. `WSOY` = 387, `HSFS` = 85 (Helsingin Science Fiction Seura ry), `AIKAKONE` = 6 (Aikakone ry, no books).

### TestPublisherIndex (5 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_every_publisher_once` | no parameters | total = publishers in the table; as many rows, no id twice |
| `test_counts_and_years_match_the_editions` | every row | edition count, first and last year = SQL `count`, `min`, `max` over `edition` (0, null, null without editions) |
| `test_row_payload` | WSOY | name, full name Werner Söderström Oy, over 2,000 editions from before 1900, no magazines, no edition list |
| `test_magazines_with_issue_counts` | HSFS; Aikakone ry | HSFS publishes Tähtivaeltaja; Aikakone ry has no editions and exactly Aikakone with its issue count from SQL |
| `test_ordered_by_name` | no parameters | names in `ORDER BY name, id` (the database's collation) |

---

## Publisher Page Tests

**File:** `tests/api/test_publisherpage.py`

The new publisher page (`GET /api/publishers/<id>/summary`, `GET /api/publishers/<id>/editions`). Expected values come from SQL on the
test database. `WSOY` = 387, `HSFS` = 85 (publishes Tähtivaeltaja), `LE_GUIN_FIRST` = 4573 (*Pimeyden vasen käsi*, WSOY 1976).

### TestPublisherSummary (5 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_facts` | WSOY | name, full name, edition and distinct work counts and year span = SQL; description and links present |
| `test_series_with_counts_and_years` | WSOY | every series of the publisher, each with its edition count and years from SQL (0 and null without editions) |
| `test_genres_count_works_not_editions` | WSOY | genres with distinct work counts = SQL, most first; the biggest genre's count is below its edition count (reprints count once) |
| `test_magazines_with_years_and_issues` | HSFS; WSOY | Tähtivaeltaja's issue count and years = SQL, a type field; WSOY has none |
| `test_unknown_and_bad_ids` | 999999; `x` | 404; 400 |

### TestPublisherEditions (12 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_first_page_oldest_first` | no parameters | total = SQL; page 1, 100 rows; years ascending from the publisher's first |
| `test_pages_do_not_overlap_and_end_empty` | page 2; past the last page | no id twice; an empty list |
| `test_row_payload` | 1976 | Le Guin's printing: title, year, version and number, original and its year, author, genre SF, translator Kalevi Nyytäjä, Sci-fi -sarja, the work's book series Hain-sarja (and *Maameren velho*'s Maameren tarinat 1), cover or null, no marks for a visitor |
| `test_year_range` | 1976–1977 | total = SQL; every row in the range |
| `test_genre` | `genre=SF`; with 1976; `genre=nosuch` | total = SQL over the works in SF, every row SF; Le Guin's 1976 SF printing in and *Maameren velho* (fantasy) out; none |
| `test_first_editions_only` | `first=1`, 1976; `first=x` | total = SQL with laitos 1 (or none) and printing 1, every row so, Le Guin's printing in, fewer than all of 1976; 400 |
| `test_text_matches_author_or_title` | `le guin`; `pimeyden`; `left hand` | finds the printing by author (all rows Le Guin's), title and original title |
| `test_sorts` | newest; title; author | years descending; the first 50 ids = SQL `ORDER BY coalesce(nullif(trim(edition title), ''), work title), pubyear, id` (an empty edition title sorts by its work's) and `author_str, pubyear, title, id` |
| `test_own_marks_for_the_user_only` | Test User owns the printing (condition 2, removed afterwards) | visitor: not owned; Test User: owned, not wishlisted |
| `test_own_counts_follow_the_filters` | Test User owns Le Guin's 1976 printing and a 2002 one, wishes for *Maameren velho* 1976, owns another publisher's printing (removed afterwards) | visitor and summary: no counts; all printings: owned = SQL, 1 wished (page 1 holds only 100); 1976: owned = SQL for 1976, 1 wished; `pimeyden`: 1 owned, 0 wished |
| `test_an_expired_token_asks_for_a_new_one` | a token that expired 10 s ago | 401 "Token has expired" |
| `test_bad_parameters` | rows 7, page 0, sort x, year_min x; publisher 999999 | 400 each; 404 |

---

## Tag Index Tests

**File:** `tests/api/test_tagindex.py`

The light tag list for the new tag list page (`GET /api/tagindex`). Expected values come from SQL on the test database; a tag's
count is its `worktag`, `storytag`, `articletag` and `bookseriestag` rows together.

### TestTagIndex (9 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_a_group_lists_its_used_tags_by_name_with_counts` | type 2 | ids and counts equal SQL for used Alagenre tags by name; each tag has only id, name, count, seriescount |
| `test_group_counts_for_the_tabs` | none | groups in tab order 2, 3, 1, 4, 5, 6, 7; Aihe's count includes tags without a type |
| `test_default_group_is_alagenre` | none; type 2 | the same tags |
| `test_letter` | type 1, letter a; Ä | every name starts with that letter |
| `test_other_initials` | type 6, letter 0 | every name starts with something other than A–Ö |
| `test_search_ignores_the_letter_and_counts_per_group` | type 1, letter B, q aika | every name contains "aika"; group counts equal SQL per group |
| `test_sort_by_count` | type 1, letter A, sort count | counts descending |
| `test_unused_tags_only_when_asked` | an unused tag's group; with unused 1 | not listed; listed with count 0 |
| `test_bad_parameters` | type x or 99, letter ab, sort random | 400 each |

### TestTagIndexSeries (1 test)

| Test | Input | Assertions |
|------|-------|------------|
| `test_series_only_tag_counts_and_is_not_unused` | a new tag linked only to a series | not listed before the link without unused; after it, listed with and without unused=1 with count 1 and seriescount 1; not among the count 0 rows of unused=1 |

---

## People List Tests

**File:** `tests/api/test_peopleindex.py`

The people list page's endpoint (`GET /api/peopleindex`). Expected values come from SQL; `KING` = "King, Stephen".

### TestPeopleIndex (10 tests)

| Test | Input | Assertions |
|------|-------|------------|
| `test_pages_and_totals` | none; page 2; rows 200 | total = named people; page 1, 50 rows; page 2 disjoint; 200 rows |
| `test_row_has_own_counts_per_role` | q "King, Stephen" | each count equals its SQL (works, stories, translations, edited, covers, illustrations); works > 10; fields present; roles has 1, not 6 |
| `test_name_search_from_the_start_of_a_word` | q king | King, Stephen found; every row has a word of name or alt_name starting with "king" |
| `test_letter` | initial Ä | every name starts with Ä |
| `test_role_filter` | role 2 | total = named people with role 2 in any contributor table; each row has role 2 |
| `test_nationality_and_birth_years` | King's country, born 1940–1950 | results; each row of that country and in the range |
| `test_sort_by_each_count_both_ways` | works, translations, covers; desc and asc | descending (first > 0); ascending |
| `test_years_and_nationality_sort_with_empty_values_last` | born, died, nationality; asc and desc | first row has a value; the last row of the last page has none |
| `test_name_sort_and_nameless_records_only_on_request` | sort name desc; unnamed 1 | descending; the total grows by the nameless records |
| `test_bad_parameters` | rows 7, page 0, sort x, dir up, role 9 or x, nationality x, born_min x, initial AB | 400 each |

---

## Publisher Series Page Tests

**File:** `tests/api/test_pubseriespage.py`

The new publisher series pages. `SCIFI` = 180 (WSOY's Sci-fi -sarja, 55 books, unnumbered); `_numbered()` = the series with the
most numbered books. Expected values come from SQL.

| Test | Input | Assertions |
|------|-------|------------|
| `TestPubseriesIndex::test_every_series_with_counts_and_trimmed_names` | none | one row a series; editions and years equal SQL; publisher id; names trimmed; Sci-fi -sarja WSOY, 55 |
| `TestPubseriesSummary::test_facts_genres_and_authors` | 180 | name, publisher, count and years from SQL; unnumbered; SF's work count; the top author's book count; authors descending, at most 10; links and description present |
| `TestPubseriesSummary::test_numbered_series` | the numbered series | `numbered` true |
| `TestPubseriesSummary::test_unknown_and_bad_ids` | 99999999; x | 404; 400 |
| `TestPubseriesEditions::test_unnumbered_series_in_publication_order` | 180 | 55; years ascending; every row in the series; `own` present |
| `TestPubseriesEditions::test_numbered_series_in_number_order` | the numbered series, rows 200 | numbers ascending, books without one after them |
| `TestPubseriesEditions::test_author_and_title_sorts_and_paging` | 180, sort author; rows 50, page 2; sort title | ids equal SQL by author_str, year, title, id; 50 and 5 rows; total 55 |
| `TestPubseriesEditions::test_bad_parameters_and_unknown_series` | sort x, rows 7, page 0; 99999999 | 400 each; 404 |

---

## Book Series Page Tests

**File:** `tests/api/test_bookseriespage.py`

The new book series pages. `DISCWORLD` = 488 (Kiekkomaailma, 34 books), `WARRIORS` = 374 (Soturikissat, 10 subseries). Expected
values come from SQL.

| Test | Input | Assertions |
|------|-------|------------|
| `TestBookseriesIndex::test_every_series_with_counts_years_parent_and_authors` | none | one row a series; works and original years equal SQL; parent id; trimmed names; Discworld 34 with Terry Pratchett; a Soturikissat subseries names its parent |
| `TestBookseriesSummary::test_discworld_facts` | 488 | name; 34 works, none in subseries; author; first Finnish year = SQL = 1993; publishers; no subseries or parent; the top genre's work count |
| `TestBookseriesSummary::test_subseries_cards_oldest_first_with_counts` | 374 | 10 subseries; each card's work count = SQL; first years ascending; `sub_works` adds them up |
| `TestBookseriesSummary::test_a_subseries_names_its_parent` | a child of 374 | `partof` = Soturikissat |
| `TestBookseriesSummary::test_summary_lists_the_series_tags_by_name` | a series with tags | `tags` lists the series' tags ordered by name |
| `TestBookseriesSummary::test_unknown_and_bad_ids` | 99999999; x | 404; 400 |
| `TestBookseriesBooks::test_series_order` | bookindex bookseries 488, sort series | 34; numbers 1–4 first; Magian väri first |
| `TestBookseriesBooks::test_finnish_publication_order` | sort finnish | Noitasiskokset, then Mort; first printing years ascending |
| `TestBookseriesBooks::test_covers_only_on_request` | without and with covers=1 | no `cover`; `cover` present, some with an image |
| `TestBookseriesBooks::test_bad_bookseries` | bookseries x | 400 |

---

## Book Series Tag Tests

**File:** `tests/api/test_bookseries_tags.py`

Tags on book series. A fixture makes two series and three tags (names start with `Sarjatagitesti`) through the API and removes them
afterwards. Series are saved with `PUT /api/bookseries` or the route `PUT/DELETE /api/bookseries/{id}/tags/{tagid}`.

| Test | Input | Assertions |
|------|-------|------------|
| `test_save_series_tags_and_read_back` | save tags a, b; then only b | `GET /api/bookseries/{id}` lists a and b with id, name, type; a shorter list removes the rest |
| `test_save_series_creates_new_tag_by_name` | `{id: 0, name}` and `{name}` with the same new name | one tag is created and linked |
| `test_create_series_with_tags` | POST /api/bookseries with tags | 201; the new series has the tag |
| `test_series_tag_change_logged` | tags a, then b, then b again | log rows for `Asiasanat` hold the old names ('' then a); an unchanged list adds none |
| `test_tag_info_lists_series` | tag a on two series | `GET /api/tags/{id}` `bookseries` lists both by name; an unused tag has an empty list |
| `test_tag_count_includes_series` | tag a on one series | `/api/tagsquick` `seriescount` 1 for a, 0 for b |
| `test_merge_moves_series_tags` | a and b on series, merge | both series end with the kept tag; two `bookseriestag` rows |
| `test_delete_refused_when_series_use_tag` | tag c on a series; delete | 400 "Asiasanaa käytetään kirjasarjojen kanssa."; after removing the tag the delete is 200 |
| `test_delete_series_removes_its_tags` | delete a series with a tag | 200; the tag no longer lists the series |
| `test_put_delete_series_tag_route` | PUT twice, DELETE twice | 200 each for PUT and the first DELETE; log `Lisätty: ...` once, last `Poistettu: ...`; second DELETE 400 |
| `test_series_tag_route_errors` | series id x; unknown series; unknown tag | 400; 404; 404 |
| `test_series_tag_route_requires_admin` | no login | 401 or 403 for PUT and DELETE |
| `test_save_series_rejects_malformed_tags` | tags `'x'`, `{id: 1}`, `[1]`, `[None]` (4 cases) | 400 "Virheelliset asiasanat."; nothing saved |
| `test_save_series_rejects_unknown_tag_id` | tag id 999999 or 'abc' (2 cases) | 400 "Asiasanaa ei löydy: ..."; the series keeps no tags |

---

## Short Story Index Tests

**File:** `tests/api/test_shortindex.py`

The paged short story index for the new index page (`GET /api/shortindex`). Expected values come from SQL; the person match is
from the start of the name or alternative name or a word of it, the real person behind a pen name included.

| Test | Input | Assertions |
|------|-------|------------|
| `test_every_story_one_page_at_a_time` | none; page 2; rows 25 | total = every story; page 1, 50 rows; page 2 disjoint; 25 rows |
| `test_row_payload` | person Sinisalo, role 1 | the row's fields; type name; contributors with person and role; `matched_roles` has 1 |
| `test_person_matches_every_role_by_default` | person Sinisalo | total = stories she contributed to in any role |
| `test_role_narrows_the_person` | person Sinisalo, role 1 | total = her written stories, fewer than any role; each row's `matched_roles` has 1 |
| `test_title_original_title_and_years` | orig_title the, 1950–1959; title kissa | total equals SQL; years in range; results |
| `test_types_several_and_awarded_only` | type 4,5; awarded 1 | totals equal SQL; types in the set; every row awarded |
| `test_magazine` | magazine 47 | total = stories in its issues; each row has an issue of it |
| `test_sorts` | sort title, year, newest, author | ids by title equal SQL; years ascending; newest starts with a year; author sort works |
| `test_bad_parameters` | rows 7, page 0, sort x, role 9 or x, type a, magazine x, year_min x | 400 each |

---

## User Books Tests

**File:** `tests/api/test_userbooks.py`

A user's lists one page at a time for the new profile page (`GET /api/users/<id>/books`). The `collector` fixture gives the first
user 55 owned editions (conditions 1–5 in turn, the first with the note "testnote"), 5 wishlisted ones and 3 read works (opinions 1,
0, none), and removes them afterwards.

| Test | Input | Assertions |
|------|-------|------------|
| `test_owned_paged_with_counts` | none; page 2; rows 50 | counts equal SQL; total = owned; page 1 of 25; page 2 disjoint; 50 rows; the row's fields |
| `test_wishlist` | list wishlist | total = wishlisted; the fixture's editions listed |
| `test_read_list_with_opinions` | list read; opinion 1; opinion none | total = read; the fixture's opinions; filters keep only those |
| `test_search_and_condition` | q testnote; condition 3 | the noted row only; total = SQL for K3, every row K3 |
| `test_sorts` | sort year, newest, condition, title | years ascending, descending; condition best first; title works |
| `test_bad_parameters_and_unknown_user` | list x, rows 7, page 0, sort x, condition x, opinion x; user 99999999; user x | 400 each; 404; 400 |

---

## Latest Additions and Change Feed Tests

**File:** `tests/api/test_latestfeed.py`

The new latest additions page (the index endpoints' `sort=added`, `GET /api/latesteditions`) and changes page
(`GET /api/changefeed`). The feed tests add four log rows named "ZZFEED …" dated today (three changes to one work's fields
Asiasanat, Linkit, Asiasanat; one new person) and remove them afterwards.

| Test | Input | Assertions |
|------|-------|------------|
| `TestLatestAdditions::test_works_stories_and_people_newest_first` | bookindex, shortindex, peopleindex with sort added, rows 20; page 2 | ids equal SQL by id descending (named people); page 2 disjoint |
| `TestLatestAdditions::test_latest_editions` | rows 20; page 2; rows 7 | ids by id descending; total; the row's fields; page 2 disjoint; 400 |
| `TestChangeFeed::test_groups_join_the_fields_and_counts_add_up` | q ZZFEED | the work's item joins Asiasanat, Linkit, counts 3, has its work id; total 4; per-day counts add up to the total; the person's item |
| `TestChangeFeed::test_visitors_get_no_user_names_or_old_values` | q ZZFEED as a visitor, then as Test Admin | no `user` or `old_value` and no user list; an admin gets the user's name and the list |
| `TestChangeFeed::test_filters` | type Teos; action lisatty; type muut | only works; only additions; none of the four main tables |
| `TestChangeFeed::test_paged_by_day` | period 365, days 2; before next_before | at most two days, newest first; the next page's days are older |
| `TestChangeFeed::test_bad_parameters` | period x, days 0, action x, before x | 400 each |

---

## Search Titles-Only Tests

**File:** `tests/api/test_search.py`

`GET /api/searchhits?titles=1` ('Vain nimet') matches a person's alt_name and other_names as name fields.

| Test | Input | Assertions |
|------|-------|------------|
| `TestSearchTitlesOnlyPersonAltNames::test_other_names_match_is_found_titles_only` | Farland | person 290 (Wolverton, Dave; other name David Farland) among the hits |
| `TestSearchTitlesOnlyPersonAltNames::test_alt_name_match_is_found_titles_only` | Wolverton | person 290 among the hits |
| `TestSearchTitlesOnlyPersonAltNames::test_unrelated_term_is_not_found_titles_only` | Xyzzyfoobarnonexistent12345 | no hits |

## Search Hits Tests

**File:** `tests/api/test_searchhits.py`

`GET /api/searchhits`, the search with each hit's facts for the menu's search box and the new results page.

| Test | Input | Assertions |
|------|-------|------------|
| `TestSearchHits::test_same_hits_and_order_as_search_with_fts` | asimov, titles, limit 500 | the same (type, id) list as search_with_fts; total; counts add up |
| `TestSearchHits::test_limit_keeps_total_and_counts` | aikakone with limit 500, 5 and none | five hits; total and counts unchanged; 50 by default |
| `TestSearchHits::test_work_facts` | asimov, titles | a work's year and type equal SQL; anthologies without an author have editors; some hit has a cover |
| `TestSearchHits::test_story_and_person_facts` | asimov, titles | a story's year and type, a person's dob and dod equal SQL |
| `TestSearchHits::test_bad_parameters` | no q, q "as", limit 0, 501, x | 400 each |
| `TestIssueTitle::test_number_and_year` | Portti, number 2, 2001 | "Portti 2/2001" |
| `TestIssueTitle::test_falls_back_to_count_cover_number_or_year` | count, cover number, nothing | "Tähtivaeltaja 7B/1990", "Tähtivaeltaja 3/1990", "Tähtivaeltaja" |

---

## Cover Resize Tests

**Files:** `tests/test_covers.py`, `tests/api/test_cover_uploads.py`

Uploaded covers are resized on the server to exactly 500 px high
(`app/covers.py`). **Fixture:** `tests/fixtures/covers/vandermeer_700.jpg`,
a real 700 px cover from the site. Unit tests work on copies in
`tmp_path`; API tests use `upload_dirs` (conftest's temporary cover
folders), Test Admin, edition 86 and a temporary issue of magazine 12
(deleted in teardown).

### resize_cover (8 tests, `tests/test_covers.py`)

| Test | Input | Assertions |
|------|-------|------------|
| `test_tall_cover_shrinks_to_500` | the 700 px fixture | 500 high, width in proportion |
| `test_matches_inter_area_reference` | the fixture | mean absolute difference to `cv2.resize(..., INTER_AREA)` < 2.0 |
| `test_small_cover_is_enlarged` | 200×300 noise JPEG | 333×500 |
| `test_500_px_jpeg_kept_byte_for_byte` | 330×500 JPEG, quality 70 | True; bytes unchanged |
| `test_written_with_444_sampling` | the fixture | every SOF0 component sampling byte is 0x11 |
| `test_unreadable_returns_false_and_leaves_file` | `b'not an image'` | False; bytes unchanged |
| `test_exif_orientation_applied` | 400×200 JPEG with Exif orientation 6 | stored 250×500 (upright) |
| `test_grayscale_jpeg` | 400×700 grayscale JPEG | 3 channels, 286×500 |

### Upload endpoints (6 tests, `tests/api/test_cover_uploads.py`)

| Test | Input | Assertions |
|------|-------|------------|
| `test_edition_upload_is_500_high` | the fixture enlarged to 1000 px, POST `/api/editions/86/images` | 200; one new image; stored file 500 high; WebP thumbnail exists |
| `test_issue_upload_is_500_high` | same, POST `/api/issues/<id>/images` | 200; one image; stored file 500 high |
| `test_unreadable_upload_refused[edition/issue]` | `b'not an image'` as `broken.jpg` | 400 with `Kuvaa ei voitu lukea`; no new file; image list unchanged |
| `test_write_failure_removes_file[edition/issue]` | `resize_cover` patched to raise `OSError` | 500; no new file; image list unchanged |

---

## Sovitukset: Wikipedia Link Tests

**Files:** `tests/test_adaptation_links.py`, `tests/test_adaptation_sources.py`,
`tests/api/test_adaptations.py`, `tests/api/test_works_extra.py`

A Wikipedia article is an adaptation link only when a film or series row is
stored for it (migration 057); a work's other Wikipedia links (usually the
book's own article) are ordinary links and never read. Design: suomisf-ui
`docs/ui-redesign/pages/sovitukset.md`, "Wikipedia links and Muokkaa
sovituksia". **Fixtures:** `tests/fixtures/adaptations/wikipedia_*.json`
(real Wikipedia page lookups saved by `scripts/capture_adaptation_fixtures.py`;
the Wikidata fixtures now keep their `fiwiki` / `enwiki` sitelinks) and
`wikipedia_canonical_vectors.json` (shared with suomisf-ui). API tests use
Test Admin, works 2949 and 3272 (tagged elokuva) with stand-in readers; their
links and rows are put back afterwards.

### Address parsing (24 cases, `tests/test_adaptation_links.py`)

| Test | Input | Assertions |
|------|-------|------------|
| `test_wikipedia_vectors[...]` | each vector: encoded and plain titles, ä, `'`, `&`, `?`, `%`, `/`, spaces, `m.` host, fragment, query, lower-case first letter; `sv.`, `www.`, `/w/index.php`, empty title, look-alike host | `source_id` and canonical address as in the file, or None |

### Readers (15 tests, `tests/test_adaptation_sources.py`)

| Test | Input | Assertions |
|------|-------|------------|
| `test_wikidata_gives_the_finnish_article` | Q114819 | `ext_ids['wikipedia'] == 'fi:Dyyni_(vuoden_1984_elokuva)'` |
| `test_wikidata_gives_the_english_article_when_there_is_no_finnish_one` | Q847094 | the en article |
| `test_wikidata_without_fi_or_en_article_gives_none` | Q114819 without sitelinks | no `wikipedia` key |
| `test_resolve_wikipedia[...]` | fi film, en-only series, en redirect | Q114819, Q847094, Q23572; the page's own language asked |
| `test_resolve_missing_page_is_not_an_adaptation` | missing fi page | `NotAnAdaptation` |
| `test_resolve_wikipedia_down` | connection error | `AdaptationReadError`, not `NotAnAdaptation` |
| `test_resolve_wikipedia_only_asks_fi_or_en[...]` | `evil.example/#:Dune`, `sv:Dune`, `fi`, `:Dune`, `FI.evil:Dune` | `NotAnAdaptation`; no request made (the host comes from the id) |
| `test_read_wikipedia_film` | fi Dune 1984 article | film, Dyyni, 1984; `ext_ids['wikidata'] == 'Q114819'` |
| `test_read_wikipedia_book_article_is_not_an_adaptation` | fi Dune novel article | `NotAnAdaptation` |

### Lines (6 tests, `tests/api/test_adaptations.py`)

| Test | Input | Assertions |
|------|-------|------------|
| `test_book_wikipedia_article_is_an_ordinary_link` | work 2949 saved with the novel's fi article | no reader called, no row, no lines; the link stays on the work |
| `test_stored_wikipedia_article_is_a_line` | stored row; link as a mobile/space/fragment variant | one line `wikipedia:fi:…`, canonical link, details, not TMDb data; work on `/api/adaptations` |
| `test_wikipedia_joins_the_tmdb_line` | TMDb link + stored article, same IMDb id | one `tmdb:movie/841` line with both links |
| `test_wikidata_link_joins_the_wikipedia_line_of_its_item` | article row and Wikidata item without IMDb ids | one line: Wikipedia, Wikidata |
| `test_rejected_wikipedia_row_is_no_line` | stored row with a "ei elokuva eikä sarja" error | no lines |
| `test_running_wikipedia_series_is_refreshed_through_its_reader` | running article row 31 days old | `refresh` calls the `wikipedia` reader |

### Lisää sovitus stores the article (12 tests, `tests/api/test_adaptations.py`)

Work 1 (untagged); its links, tags and the rows are put back afterwards.

| Test | Input | Assertions |
|------|-------|------------|
| `test_add_stores_the_finnish_article_instead_of_wikidata` | Q114819 whose item lists a fi article; save | links to add: Wikipedia, TMDb, IMDb, Elonet, IA; the article saved as `Wikipedia`; no Wikidata link; a `wikipedia` row with `ext_ids.wikidata`; one line |
| `test_add_stores_the_english_article_when_there_is_no_finnish_one` | only an en article | the en address added; its row stored |
| `test_add_without_article_keeps_the_wikidata_link` | no fi/en article | the Wikidata link added; no `wikipedia` row |
| `test_add_when_the_work_has_the_wikidata_link_adds_the_article` | work already has the Wikidata link | existing; the article added; one line with both |
| `test_add_when_the_work_has_the_article_is_existing` | work already has the stored article | existing; the article not added again |
| `test_add_from_a_wikipedia_address[...]` | the fi article as canonical, with spaces and no scheme, encoded on the mobile host with a fragment | 200; qid Q114819; only the `wikipedia` reader called, with the canonical id |
| `test_add_from_a_book_article_400` | the novel's fi article; save | 400 "ei elokuva eikä sarja…"; no row |
| `test_add_other_wikipedia_addresses_400[...]` | sv article, `/w/index.php?title=` | 400 naming "Wikipedia-osoite" |

### Muokkaa sovituksia (22 tests, `tests/api/test_adaptations.py`)

`GET /api/works/:id/adaptations/edit`, `PUT /api/works/:id/adaptations`,
`POST /api/works/:id/adaptations/remove` (migration 058: `adaptation.overrides`).
Works 2949 and 3272 (tagged elokuva); links, tags and rows put back afterwards.

| Test | Input | Assertions |
|------|-------|------------|
| `test_override_shows_on_the_line_and_the_source_values_stay` | TMDb line; directors and first year typed | line shows them; `overridden`, `target`; edit data keeps `source_data` and `overrides`; `Sovitus` history row |
| `test_empty_overrides_reset_to_the_source` | `directors: []`, then `{}` | no directors, then the source's again |
| `test_overrides_survive_a_reread` | override, then `read_source_item` | overrides and the shown title kept |
| `test_overrides_on_the_article_still_apply_after_a_tmdb_link_joins` | override on the Wikipedia line; TMDb link added in the work form | key becomes TMDb; the override still shows |
| `test_imdb_only_line_gets_details_by_hand` | IMDb-only line; kind, title, year | line read with details; an `imdb` row never fetched and never due for refresh |
| `test_save_refuses_bad_input[...]` | non-adaptation link, no links, unknown field, year as text, kind "play", directors as text | 400 naming it; links unchanged |
| `test_stale_key_409` | unknown key to save and remove | 409; links unchanged |
| `test_add_by_link` | key null, TMDb address without scheme | read at once; canonical link `TMDb`; one line; `Linkit` history row |
| `test_new_wikipedia_link_is_read_and_stored` | key null, the fi article | `wikipedia` row stored; its line |
| `test_new_wikipedia_link_to_a_book_400` | the novel's article added to a line | 400 "ei elokuva eikä sarja"; links unchanged; no row |
| `test_removing_a_link_removes_every_variant` | line with TMDb, IMDb and a mobile IMDb variant; saved with TMDb only | both IMDb links gone |
| `test_remove_one_line_keeps_the_others_and_the_tag` | two lines, remove one with `remove_tag` | one line left; tag kept |
| `test_remove_the_last_line[True/False]` | the only line | no links; tag removed only when asked |
| `test_shared_adaptation` | both works link the same TMDb film | `work_count` 2; an override shows on the other work; removal leaves the other work's line |
| `test_edit_routes_need_admin` | no login | 401/403/422 for all three |

`test_listing_shape` now also expects `overridden` and `target` on each line.

### Converting Wikidata links (9 tests, `tests/test_convert_wikidata_links.py`)

`convert_wikidata_links` (scripts/convert_wikidata_adaptation_links.py) on
links and rows created on work 2949 and removed afterwards (also the history
rows written); the Wikidata reads are stand-ins.

| Test | Input | Assertions |
|------|-------|------------|
| `test_dry_run_reports_and_writes_nothing` | Wikidata film link | a `converted` line with the article; links and rows unchanged |
| `test_apply_converts_copies_the_row_moves_overrides_and_logs` | the same with an override, `--apply` | the article as `Wikipedia`, no Wikidata link; a `wikipedia` row copied (with `ext_ids.wikidata`) holding the override, the item's emptied; a `Linkit` history row in the admin's name; the line shows the article and the override |
| `test_the_article_already_on_the_work_removes_the_wikidata_link` | the work has both | the Wikidata link deleted; the article once; a `removed` line |
| `test_book_items_are_left_alone` | a rejected (book) item | link kept; no read; no report line |
| `test_item_without_article_is_kept_and_listed` | item with no fi/en article | link kept; a `kept` line |
| `test_stored_article_is_used_without_a_read` | the item's row knows its article | converted without a read |
| `test_second_run_does_nothing` | apply twice | the second run reports nothing and reads nothing |
| `test_read_failure_is_reported_and_changes_nothing` | the read fails | link kept; a `failed` line |
| `test_apply_needs_a_user` | apply without a user | `ValueError` |

### Admin filter (1 test, `tests/api/test_works_extra.py`)

| Test | Input | Assertions |
|------|-------|------------|
| `test_random_incomplete_adaptation_link_stored_wikipedia` | a tagged work without adaptation links gets an unstored article, then a stored one | total unchanged, then one less |
| `test_random_incomplete_adaptation_link_series_has_one` | a tagged work without adaptation links moved into a sub-series; its parent series gets a non-adaptation link, then a TMDb link | total unchanged, then one less (a series chain's adaptation link takes the work off the list) |

### Series own adaptation links (5 tests, `tests/api/test_adaptations_owners.py`)

A series is saved with a TMDb link; the readers are stand-ins. The series
and rows are removed afterwards.

| Test | Input | Assertions |
|------|-------|------------|
| `test_series_save_reads_new_links_when_tagged` | POST series with TMDb link and tag tv-sarja | reader called once for `tv/99999931`; row without error |
| `test_untagged_series_reads_nothing` | untagged series with TMDb and Wikipedia links; then the tag added | no reads; after the tag only TMDb is read, never Wikipedia |
| `test_series_save_survives_reader_error` | reader raises `AdaptationReadError` | save and next PUT 200; row has the `error` |
| `test_job_reads_unread_series_links` | tagged series with TMDb link, no row | `unread_links` lists it |
| `test_owner_object_kinds` | work, missing series, a short story | objects or None; a story has no links, so `_parsed_links` is empty |

### Series adaptations inherited by works (6 tests, `tests/api/test_adaptations_owners.py`)

`GET /api/works/:id/adaptations` with series links. Series 364 (Siilon
saaga) and its works 3097 (Siilo, tagged tv-sarja) and 3098 (Siirros,
untagged) come from the dump; work 3272 (tagged elokuva, no series).
Fixture `inherited` checks no `tv/125988` / `en:Silo_(TV_series)` rows
exist, and afterwards removes the tag and links given to 364, the links
added to 3097 / 3272, the rows, and the PREFIX series and works.
`_silo_rows` stores a TMDb row `tv/125988` and an English Wikipedia row
of the same item with `tmdb_id` set; `_tag_series` gives a series tag
tv-sarja and one link; `_new_series` / `_new_work` make PREFIX rows.

| Test | Input | Assertions |
|------|-------|------------|
| `test_untagged_work_shows_series_adaptation` | 364 tagged with the TMDb link; untagged work 3098 | one line `tmdb:tv/125988`, `via` = `{bookseries, 364, Siilon saaga}`, its one link |
| `test_subseries_work_inherits_parent_series` | tagged parent series with the link, child series, a work in the child | the line, `via` = the parent |
| `test_same_film_own_and_series_one_line` | 3097 has the TMDb link, 364 the Wikipedia link of the same item | one line, both links (TMDb first), `via` = 364 |
| `test_parent_cycle_terminates` | series a and b each other's parent, b tagged, a work in a | `series_chain` = [a, b]; one line, `via` = b |
| `test_untagged_series_gives_nothing` | 364 has the TMDb link but no tag | 3098 has no lines |
| `test_existing_work_lines_unchanged` | 3272 with its own TMDb link | the exact line dict as before plus `via: None` |

### Series adaptation routes and inherited links in the work editor (13 tests, `tests/api/test_adaptations_owners.py`)

`/api/bookseries/:id/adaptations…` and the work edit, save and remove
routes with series links. Everything is made by the tests: fixture `owned`
sets stand-in readers that answer `SERIES_TV` (a TV series with TMDb
`tv/99999932`, IMDb `tt99999931`, English article
`en:Sovsarjatesti_(TV_series)`) and removes, before and after, the PREFIX
works with their links, tags and history, the PREFIX series (`_clean`) and
the `OWN_IDS` rows. `_series_with_line` stores the TMDb row and makes a
series tagged tv-sarja with the TMDb link, a work of it tagged tv-sarja
with its own IMDb link of the same item, and an untagged work of it.

| Test | Input | Assertions |
|------|-------|------------|
| `test_series_add_from_wikidata` | Lisää sovitus `Q99999931` on an untagged series: preview, save, preview again | preview: tag tv-sarja, links Wikipedia, TMDb, IMDb, nothing saved; save: the three series links, the tag, `Linkit` in the series' history, one line with `via` null; again: `existing`, nothing to add |
| `test_series_edit_save_remove` | series edit data; save the line with the IMDb link and `title_fi`; remove with `remove_tag` | links `inherited` false and `own` true, `via` null; series links TMDb + IMDb, override stored, `Linkit` and `Sovitus` logged; the untagged work shows the override; remove: no series links, no tag, `Asiasanat` logged, the work's line gone, the other work's own IMDb link kept |
| `test_series_stale_line_409` | save and remove an unknown key on the series | 409 both; series links unchanged |
| `test_series_routes_unknown_404` | series 0 | public and edit route 404 |
| `test_series_edit_routes_need_admin` | anonymous client | public route 200; edit, save, remove, wikidata 401/403/422 |
| `test_work_edit_marks_inherited_links` | edit data of both works | tagged work: one line, `via` the series, TMDb `inherited` true (`own` false), IMDb `inherited` false (`own` true); untagged work: the line, every link inherited; the public route has no `inherited` |
| `test_work_remove_keeps_series_links` | override on the TMDb row; remove the line on the tagged work; remove again | 200; the work's IMDb link gone, the series link and the override stay, both works still show the line; the second remove 409 (Review Focus 3) |
| `test_work_save_refuses_inherited_link_change` | save without the series link, with it changed, with changed overrides (the TMDb row is reached only through the series); then with the IMDb link changed | 400 "Kirjasarjan linkkejä muokataan kirjasarjan sivulla." three times, nothing changed; last 200: only the work's own link changes, the series link is not copied |
| `test_work_count_includes_inheriting_works` | the two works, a work of a sub-series, another work with its own TMDb link | `work_count` 4 from the series' and from that work's edit data |

Fix round 1 (4 tests, same file and fixture). `_wiki_row` stores the
series' English article row of the item (knows the TMDb id) with
overrides; `_all_overrides` maps the OWN_IDS rows to their overrides;
`_work_log` lists a work's history fields.

| Test | Input | Assertions |
|------|-------|------------|
| `test_work_save_mixed_line_overrides_unchanged` | TMDb row `{year_start: 2024}` owned by the work (target), article row `{title_fi: X}` by the series; save `{}`; then the stored overrides with an own IMDb link added | first 400 (series message), no override changed, nothing logged; then 200, IMDb link added, overrides unchanged, no `Sovitus` log |
| `test_work_save_finds_the_own_line_split_off` | series TMDb row `{title_fi: Sarja}`; the work's IMDb link changed to another item's, overrides `{title_fi: Oma}`; then echoing `{title_fi: Sarja}` | first 400 (the line had a via; series message), links unchanged; then 200, the IMDb link changed, `Sarja` kept and no override written on the new IMDb line; two lines |
| `test_new_line_does_not_copy_series_link` | new line (key null) with the series' TMDb link and another IMDb link | 200; the work gets only the IMDb link |
| `test_add_from_wikidata_shown_through_series` | Lisää sovitus of the series' film on the untagged work: preview, save | `existing`, no links, no tag; the save adds no links or tag |

### Sovitukset listing with series items (6 tests, `tests/api/test_adaptations_owners.py`)

`GET /api/adaptations` with `owner_kind` and book series items; no line
is listed twice. Fixture `listing` (on top of `owned`) also removes the
PREFIX works' genres and clears the PREFIX series' `parent_id` before
and after. `_book` makes a work of a series with title, bookseriesorder,
pubyear, author_str and an optional genre (`_genres`: the first two
genres by id); `_item` finds an item by `owner_kind` and id.
`test_listing_work_row_drops_series_film` uses fixture `inherited`.

| Test | Input | Assertions |
|------|-------|------------|
| `test_listing_series_item` | tagged series with the TMDb link, two works (order 2 and 1, genre 1) and a work of an untagged sub-series (genre 2) | exact key set (`cover` included); `works` in series order, sub-series last; `authors` once each, the first work's first; `years`; genres union in order; one own line, `via` null; no item for the sub-series |
| `test_listing_work_row_drops_series_film` | Siilo 3097 with the Silo TMDb link, 364 tagged with the Silo article | no work item for 3097; the series item has the TMDb line with the work's TMDb link and the series' article, `tmdb_data` true, `via` null, 3097 among its works (Review Focus 2) |
| `test_listing_work_own_line_stays` | a work of a tagged series with an IMDb link of another item | work key set (every old field plus `owner_kind`), its own IMDb line, `bookseries` |
| `test_listing_subseries_dupe_shown_in_parent_only` | parent with the TMDb link, child with the IMDb link of the same item and another IMDb link; then without the other link | parent: the TMDb line with its TMDb and the child's IMDb link, `via` null, the child's work in `works`; child: only the other line; then no child item |
| `test_listing_subseries_work_joins_parent_line` | parent with the TMDb link, untagged child; a tagged child work with the IMDb link of the same item, another with an IMDb link of another item | the parent's line has the TMDb and the work's IMDb link, `via` null; no item for that work; the other work keeps its own line; no child item |
| `test_listing_query_count_fixed` | one series item with a work; then another series, a tagged sub-series and three tagged works with links | the listing's query count is unchanged |

`tests/api/test_adaptations.py::test_listing_shape` expects
`owner_kind` in the work item's key set and picks the work item by
`owner_kind`.

### Part 2 final review fixes (5 tests, `tests/api/test_adaptations_owners.py`)

Fixtures `inherited` (the Siilo case), `listing` and `owned` as above.

| Test | Input | Assertions |
|------|-------|------------|
| `test_series_page_joins_work_links` | Siilo 3097 with the Silo TMDb link, 364 tagged with the Silo article | `GET /api/bookseries/364/adaptations`: one line `tmdb:tv/125988` with the work's TMDb link and the article, `tmdb_data` true, `via` null; equal to the series item's lines on `GET /api/adaptations` |
| `test_series_page_line_of_a_series_above_hidden` | parent with the TMDb link, tagged child with the IMDb link of the same item and another IMDb link | parent page: the TMDb line with both links; child page: only the other IMDb line |
| `test_work_save_own_link_removed_mixed_line` | TMDb row `{title_fi: Y}` owned by the work (target), article row `{}` by the series; save the TMDb line with only the article, echoing `{title_fi: Y}` | 200 (the echo is compared with the line's overrides before the save); the work's TMDb link gone, the series' article kept, no override written, no `Sovitus` log |
| `test_work_edit_shared_link_inherited_and_own` | `_series_with_line`; the tagged work also gets the series' TMDb link; save without it | edit data: TMDb `inherited` and `own` true, IMDb `own` only, `via` the series; save 200: only the work's copy removed, the series keeps it, the line's TMDb link now `own` false |
| `test_add_from_wikidata_says_inherited` | Lisää sovitus preview of the series' film on both works, then on the series | works: `inherited` true, `via` the series; series: `existing`, `inherited` false, `via` null |

### Via lock in the backend (3 tests, `tests/api/test_adaptations_owners.py`)

Fixture `owned`. `_shared_line` makes the case where every link of a
work's line is its own but the series holds one: the series holds the
English article W (row `{title_fi: X}`, knows the TMDb id); the tagged
work holds W and its own TMDb link (the key, row `{year_start: 2024}`).

| Test | Input | Assertions |
|------|-------|------------|
| `test_work_save_shared_line_keeps_series_overrides` | save the TMDb line echoing `{year_start: 2024}`, adding the own IMDb link | 200; the work has TMDb, W and IMDb; every override unchanged (W keeps `{title_fi: X}`); no `Sovitus` log; the series keeps W |
| `test_work_save_shared_line_refuses_changed_overrides` | the same save with `{year_start: 2025}` | 400 series message; links, overrides and log unchanged |
| `test_add_from_wikidata_shared_only_line_inherited` | `_series_with_line`; the tagged work's only link is the series' TMDb link; Lisää sovitus preview, then save | `inherited` true, `via` the series, no links or tag to add; the save leaves the work with only its TMDb link |

### Short story links and adaptation routes (6 tests, `tests/api/test_adaptations_owners.py`)

Part 3: a story's own adaptation links. Fixture `stories` (on top of
`clean`) removes, before and after, the PREFIX stories with their links,
tags, genres, contributors and history. Fixture `rita` (on top of
`owned`) uses story 935 (Rita Hayworth ja Shawshankin vankila, from the
dump): it checks the story has no links or elokuva / tv-sarja tag, and
afterwards removes its links, those tags and the history rows the test
added (rows there before are kept). `_create_story` POSTs a PREFIX story.

| Test | Input | Assertions |
|------|-------|------------|
| `test_tagged_story_reads_tmdb_link` | POST story with TMDb link and tag tv-sarja; then a PUT | reader called once for `tv/99999931`; row without error; the PUT reads nothing more |
| `test_untagged_story_reads_nothing` | untagged story with TMDb and Wikipedia links; a PUT; then `PUT /api/story/:id/tags/424` | no reads on create or PUT; after the tag only TMDb is read, never Wikipedia (Review Focus 5) |
| `test_job_reads_unread_story_links` | tagged story with a TMDb `StoryLink`, no row | `unread_links` lists it; `_parsed_links` of the story finds it |
| `test_story_add_edit_save_remove` | story 935: `/api/shorts/935/adaptations` empty; Lisää sovitus `Q99999931` preview, save; edit data; save the line with only TMDb and `title_fi`; unknown key; remove with `remove_tag` | preview: tag tv-sarja, nothing saved; save: story links Wikipedia, TMDb, IMDb, tag 424, `Linkit` logged, one line `tmdb:tv/99999932` with `via` null, `GET /api/shorts/935` lists the links; edit: every link `own`, none `inherited`; save 200: links TMDb only, override stored, `Sovitus` logged; unknown key 409; remove: `[]`, no links, no tag, `Asiasanat` logged |
| `test_story_routes_unknown_404` | story 0 | public, edit, save, remove, wikidata 404 |
| `test_story_edit_routes_need_admin` | anonymous client, story 935 | public route 200; edit, save, remove, wikidata 401/403/422 |

### Story lines on collections, story listing items (10 tests, `tests/api/test_adaptations_owners.py`)

Part 3, Task 9: every collection containing a tagged story
(`work_shortstory`) shows the story's lines with `via` the story.
Fixture `collections` (on top of `rita` and `stories`) removes, before
and after, the editions of PREFIX works and every `editionshortstory`
row of those editions or of PREFIX stories, and clears the PREFIX works'
series so `clean` can remove the series. `_collection(title, year,
stories, series_id)` makes a PREFIX work with one edition holding the
stories; `_new_story` a PREFIX story; `_story_link` a story link (and
tag tv-sarja). Work 3658 (Kauhun vuodenajat, tagged elokuva in the
dump, no adaptation links) contains story 935.

| Test | Input | Assertions |
|------|-------|------------|
| `test_collection_shows_story_adaptation` | `_tmdb_row`; story 935 with the TMDb link, untagged; then tagged with the IMDb link too | 3658 has no lines before and while the story is untagged; then one line `tmdb:tv/99999932`, `via` `{kind: story, id: 935, name: Rita Hayworth ja Shawshankin vankila}`, both links, TMDb data; edit data: same via, both links `inherited`, not `own` |
| `test_collection_with_two_adapted_stories` | collection with 935 (TMDb) and a PREFIX story (other IMDb) | two lines, each with its own story as `via` |
| `test_story_in_two_collections` | 935 (TMDb) in 3658 and a new collection | both show the line via 935; `work_count` 2 in the story's and the collection's edit data |
| `test_untag_story_clears_collections` | 935 (TMDb) in 3658 and a new collection; `DELETE /api/story/935/tags/424` | before: lines and a story item; after: both collections empty, no story item, the link stays (Review Focus 4) |
| `test_listing_story_item_and_collection_without_dupe` | PREFIX story (1985, a person as author, a genre, TMDb) in collections 1990 (tagged, own IMDb of the item and the other IMDb) and 2001 (untagged) | story item: exactly `owner_kind, id, title, pubyear, authors, author_str, genres, collections` (by year), `lines`: one TMDb line with the collection's IMDb link, `via` null; the 1990 work item keeps only `imdb:tt99999932`; no item for the 2001 collection |
| `test_listing_series_wins_over_story` | tagged series with TMDb; its collection holds a PREFIX story with the IMDb link of the item (fixture `listing` too) | work page: `via` the series; series item's line has TMDb and the story's IMDb link; no story item; `GET /api/bookseries/:id/adaptations` equals the item's lines |
| `test_work_save_refuses_story_link_change` | collection with 935 (TMDb) and its own IMDb link; saves of the TMDb line | dropping TMDb: 400 story message; changed overrides: 400, links and overrides unchanged; keeping TMDb, swapping the IMDb link: 200, the story keeps TMDb |
| `test_listing_query_count_fixed_with_stories` | one story in one collection; then three more stories (authors, genres, links) in three tagged collections with links | the listing's query count is unchanged; at least four story items |
| `test_story_page_lines_are_its_listing_lines` | story with TMDb, untagged then tagged (fixture `listing` too); in a collection (1990) of a tagged series with the other IMDb link, the collection's own IMDb link | untagged: page `[]`; tagged: the story item has one line `tmdb:tv/99999932` with the TMDb and the collection's IMDb link; `GET /api/shorts/:id/adaptations` equals the item's `lines` |
| `test_listing_story_author_str_as_works` | PREFIX story with two authors | item `authors` are the names; `author_str` is the names joined with " & ", as `Work.author_str` |

### Series item cover (2 tests, `tests/api/test_adaptations_owners.py`)

Follow-up 1, item 3. Fixture `covers` (on top of `listing`) removes,
before and after, the PREFIX works' chosen covers, edition images and
editions; `_cover(work, year, src)` adds an edition with one image.

| Test | Input | Assertions |
|------|-------|------------|
| `test_listing_series_cover_is_the_first_book_with_one` | tagged series: a 1970 book without a cover, a 1990 book with one, a 1980 sub-series book with one; then a 1980 book of order 0 with an edition image and a chosen cover | `cover` is the sub-series book's (`image_src`, `thumb_src`); then the order-0 book's chosen cover |
| `test_listing_series_without_covers_has_none` | tagged series, one book without a cover | `cover` null |

### Lisää sovitus suggests a book's films (14 tests, `tests/test_adaptation_sources.py`, `tests/api/test_adaptations_owners.py`)

Follow-up 1, item 1: an item that is no film or series is refused with
the films and series among its derivative works (P4969). **Fixtures:**
`tests/fixtures/adaptations/wikidata_Q968314.json` (the novella Rita
Hayworth and Shawshank Redemption, a literary work, P4969 Q172241),
`wikidata_derived_Q968314.json` and `wikidata_derived_Q190192.json` (the
batched `wbgetentities` read of the novella's and the Dune novel's
derivative works: labels, P31, P577, P580 main values), saved by
`scripts/capture_adaptation_fixtures.py --derived`. Reader tests serve
them through a stand-in `get` (`derived_get` records each request); API
tests (fixture `book_item`) run the real readers and `read_derived` on a
stand-in `get` serving the same files. A 400 saves nothing, so the API
tests need no clean-up.

| Test | Input | Assertions |
|------|-------|------------|
| `test_wikidata_book_item_rejection_carries_label_and_derivative_works` | Q968314 | `NotAnAdaptation` "ei elokuva eikä sarja: Q968314" with `qid`, fi `label`, `derived == ['Q172241']` |
| `test_wikidata_item_without_derivative_works_has_none` | Q190192 (no P4969 in its fixture) | qid, label Dyyni, `derived == []` |
| `test_resolve_failure_has_no_item` | missing fi page | `qid`, `label` None, `derived` [] |
| `test_read_derived_film_of_the_novella` | `['Q172241']` | `[{qid, label 'Rita Hayworth – avain pakoon', year 1994, kind elokuva}]`; one `wbgetentities` request, `props` `labels\|claims` |
| `test_read_derived_keeps_order_series_start_year_and_english_label` | the Dune novel's four derivative works | the item's order; miniseries `tv-sarja` with its P580 start 2000 and the en label; films' first P577 year; one request |
| `test_read_derived_drops_what_is_not_a_film_or_series` | the novella, its film, an unknown id | only Q172241 |
| `test_read_derived_missing_year_is_none` | film without P577 | `year` None |
| `test_read_derived_at_most_ten_in_one_request` | 60 film ids | the first 10; one request asking 50 ids |
| `test_read_derived_nothing_to_ask` | `[]` | `[]`, no request |
| `test_read_derived_error_raises` | 503; an `error` answer | `AdaptationReadError` |
| `test_add_book_item_suggests_its_films[...]` | work 1, series 620, story 935; Q968314 and the novella's fi Wikipedia address; save true | 400 `{msg: 'Rita Hayworth ja Shawshankin vankila (Q968314) ei ole elokuva eikä sarja. Siihen perustuvat:', suggestions: [Q172241 as above]}`; the owner's links unchanged |
| `test_add_book_item_suggestions_unread_keeps_the_refusal` | story 935, `read_derived` raises | 400 `{msg: '… (Q968314) ei ole elokuva eikä sarja.', suggestions: []}` |
| `test_add_book_item_without_films_says_so` | reader raises with qid and label, no derived ids | 400 "Dyyni (Q190192) ei ole elokuva eikä sarja.", `[]`; `read_derived` not called |
| `test_add_unknown_label_keeps_todays_text` | Wikipedia page without an item | 400 with the reader's own text, `suggestions` `[]` |

---

### Person page adaptations (8 tests, `tests/api/test_adaptations_person.py`)

`GET /api/people/:id/adaptations` (suomisf-ui issue #112). People: Frank
Herbert 1960 (work 2949 Dyyni, series 620), Emmi Itäranta 2109, Stephen
King 2286 (story 935), Barry Unsworth 1 (works, none tagged). Helper
`_items(client, person)` returns `[(owner_kind, id)]`. Fixtures:
`dune_linked` (2949 linked to the 1984 film's TMDb page, stand-in readers,
`restore` from `test_adaptations.py`), `extra_rows` (removes the alias and
workcontributor rows a test adds), `dune_series` (series 620 tagged
elokuva and linked to the same film), `rita_linked` (story 935 tagged
elokuva with an unread TMDb link). All rows are removed afterwards.

| Test | Input | Assertions |
|------|-------|------------|
| `test_person_lists_own_tagged_work` | `dune_linked`; Herbert, Itäranta | `('work', 2949)` in Herbert's list, not in Itäranta's; the item equals its `/api/adaptations` item |
| `test_pen_name_works_listed` | alias row (alias 1960, realname 2109) | `('work', 2949)` in Itäranta's list |
| `test_co_author_lists_shared_work` | workcontributor (2949, 2109, role 1) | in both Herbert's and Itäranta's lists |
| `test_editor_role_not_listed` | workcontributor (2949, 2109, role 3) | not in Itäranta's list |
| `test_series_item_by_its_works` | `dune_linked`, `dune_series` | `('bookseries', 620)` in Herbert's list, not in Itäranta's |
| `test_story_by_its_author` | `rita_linked` | `('story', 935)` in King's list, not in Herbert's |
| `test_person_without_tagged_works_skips_listing` | `_listing_items` patched to raise; Unsworth | 200 `[]` (the listing is not built) |
| `test_unknown_person_404` | person 99999999 | 404 |

## Book Suggestion Tests

**File:** `tests/api/test_suggestions.py`

`POST /api/searchworks` as the book suggestions use it.

| Test | Input | Assertions |
|------|-------|------------|
| `TestSuggestionFacets::test_total_counts_every_work_without_filters` | facets | total equals the number of works |
| `TestSuggestionFacets::test_total_follows_genre_and_decade` | genre SF; SF and 1980 | totals equal SQL; the 1980s fewer than all SF; decades [1980] |
| `TestSuggestionFacets::test_tag_counts_fit_inside_the_total` | genre SF | tag counts exist and none exceeds the total |
| `TestRandomSuggestions::test_random_ten_fit_and_exclude` | random, 10, SF; again excluding those | ten SF works; the second ten share none |

---

## Route Inventory Tests

**File:** `tests/api/test_route_inventory.py`

The routes the API serves, against `tests/fixtures/contract/routes.json`.
The FastAPI migration moves every route to another framework: these fail
when a route disappears or appears, when its protection changes, or when
text is accepted where a path wants a number. The fixture `user_headers`
(module scope) logs `Test User` in once.

| Test | Input | Assertions |
|------|-------|------------|
| `test_served_routes_match_inventory` | `served_routes()` and `frozen_routes()` as (method, path) pairs | none missing, none extra |
| `test_auth_kinds_match_inventory` | the same pairs with their auth kind: `public`, `optional`, `login`, `refresh`, `admin`, `self`, `owner`, `author` or `inline` | no pair has another kind than recorded |
| `test_admin_route_with_user_token_is_403` | every method of the 90 admin routes (107 cases), path parameters filled with 1, Test User's token | 403 and `{"msg": "Toiminto vaatii ylläpitäjän oikeudet"}` |
| `test_int_parameter_rejects_text` | each of the 53 int parameters in turn replaced by `abc`, the others by 1; the route's first method, no token. The 51 paths that then fit no route | 404 |
| `test_text_in_int_parameter_can_fit_another_route` | the other two: `GET /api/people/abc/awarded` and `POST /api/work/abc/tags/import` | only these two fit another route's pattern; 400 (the awards route of `api_people` takes any text) and 405 (the route of one tag of a work has no POST) |

---

## Route Support Tests

**File:** `tests/test_route_support.py`

`tests/support/routes.py` itself, on small hand-made paths, handlers
and routes: the inventory is only as good as its reading of paths and
of who may call a handler. No request, no database.

| Test | Input | Assertions |
|------|-------|------------|
| `test_neutral_path` | six Flask rules: no parameter, `<int:x>`, `<x>`, `<string:x>`, two parameters, a trailing slash | `{x:int}` for int, `{x}` for the others, the rest unchanged |
| `test_neutral_path_refuses_an_unknown_converter` | `/static/<path:filename>` | `ValueError` naming `path` |
| `test_parameters_and_fill_path` | `/api/work/{workid:int}/tags/{tagid}` | names with kind `int` or empty; filled with 1, with a given value for one parameter, with another default |
| `test_routes_matching_reads_int_and_text_parameters` | the routes of a work, of one tag of a work, and of the tag import | `/api/work/1/tags/import` fits two patterns, with `abc` only the tag route; a parameter is one segment and the whole path has to fit |
| `test_auth_kind` | 15 handlers: no decorator, each auth decorator, `jwt_required` with `optional=` and `refresh=`, a decorator behind a module name, `optional_user_id()` and `verify_jwt_in_request()` in the body | `public`, `login`, `optional`, `refresh`, `admin`, `self`, `owner`, `author`, `inline`; verifying in the body wins over `optional_user_id()`, a decorator over the body |
| `test_auth_kind_refuses_what_it_cannot_read` | an unknown `jwt_...` decorator, `jwt_required(fresh=True)`, a computed `optional=`, two auth decorators | `ValueError` each: a guess would hide a change of protection |
| `test_method_paths_and_auth_counts` | three routes, one with two methods | one entry per method and path with its kind; counts per kind in the order of `AUTH_KINDS` |
| `test_dump_routes_is_sorted_json_with_short_lines` | three routes out of order | valid JSON sorted by path and methods, one field per line, no line over 79 characters |

---

## Lint Baseline Tests

**File:** `tests/test_lint_baseline.py`

Lint as "no new findings". `ruff check` reports 638 findings in code
older than its rules, so the tree is compared with the counts recorded
in `tests/fixtures/contract/ruff_baseline.json` instead of having to be
clean. Counts per file and rule, not line numbers: moving code inside a
file does not trip it.

| Test | Input | Assertions |
|------|-------|------------|
| `test_no_new_ruff_findings` | `ruff_counts()` of the repo and the baseline | no file has more findings of a rule than recorded; a file the baseline does not know has none |
| `test_ruff_counts_reads_findings_per_file_and_rule` | a temporary tree with its own `ruff.toml` (rule F), a file with two unused imports and a clean file | `{'pkg/unused.py': {'F401': 2}}`; total 2 |
| `test_a_higher_count_is_reported` | E501 from 2 to 3, E741 unchanged | `app/a.py: E501 2 -> 3` and nothing else |
| `test_a_lower_count_passes` | one count lower, one file without findings any more | nothing new; `fixed_findings()` lists both |
| `test_a_finding_in_an_unknown_file_is_reported` | a file the baseline lacks, with one E501 | `app/new.py: E501 0 -> 1` |
| `test_a_rule_new_to_a_known_file_is_reported` | a known file with a rule it did not have | `app/a.py: B905 0 -> 1` |

---

## Code Rule Tests

**File:** `tests/test_code_rules.py`

Rules of the FastAPI migration, checked by parsing.

**Type hints.** `NEW_CODE` lists the places the migration has added
(`app/identity.py`, `tests/support/`,
`tests/scripts/route_inventory.py`, `tests/scripts/lint_baseline.py`);
a task that adds code adds its place. Test files are not checked, and
neither is older code that only moved (`app/impl_pageview.py`).

**Route modules.** The route modules are the 26 modules of `app` that
the frozen inventory (`fixtures/contract/routes.json`) names as the
home of a route, `route_modules()`. Importing them is how their routes
get registered, and `REGISTRAR` (`app/__init__.py`) is the only file
that may do it: they are deleted at the end of the migration, so what
other code needs from one is moved to the impl layer first.
`route_module_imports(source, package, modules)` lists the imports of
a source text as "line module"; `package` is the package of the file,
which a relative import is resolved against. The files checked are
every `.py` under `IMPORTING_FOLDERS` (`app`, `scripts`, `tests`). A
module named in a string (`patch('app.api_works.x')`) is not an import
and is not found.

| Test | Input | Assertions |
|------|-------|------------|
| `test_new_code_is_annotated` | every `.py` file under `NEW_CODE` | each function has a type hint on every parameter (`self` and `cls` excepted) and on its return value |
| `test_listed_new_code_exists` | `NEW_CODE` | every place exists, and there are files to check |
| `test_missing_annotations_are_found` | a text with unannotated parameters, `*rest`, `**more`, a nested function and a method | every missing hint is listed with its line and function |
| `test_annotated_code_has_nothing_missing` | an annotated text with a method, a classmethod and a lambda | nothing is listed |
| `test_only_the_app_imports_route_modules` | every `.py` file under `app/`, `scripts/` and `tests/` except `app/__init__.py` | none imports a route module; a failure lists each as "file:line module" |
| `test_the_app_imports_every_route_module` | `app/__init__.py` and the inventory's modules | there are 26 route modules, and the application imports exactly those: the rule above checks the modules that are really loaded |
| `test_route_module_imports_are_found` | a text of package `app` with `import app.api_works as works` (after `os`), `from app.api import x`, `from app import app, api_tags`, `from . import api_people`, `from .api_tags import x`, and an import inside a function | each is listed with its line: 1 `api_works`, 2 `api`, 3 `api_tags`, 4 `api_people`, 5 `api_tags`, 7 `api_works` |
| `test_relative_imports_are_resolved_from_the_files_package` | `from .. import api_works`, `from ..api_tags import x`, `from . import api_people`, read as a file of `app.web` and as one of `app.web.routers` | for `app.web` the first two are found (`..` is `app`); for `app.web.routers` none (`..` is `app.web`) |
| `test_other_imports_are_no_route_module_imports` | `import app`, `import api_works`, `from app import app, db_url`, imports from `app.api_helpers`, `app.api_jwt`, `app.impl_works` (a name `api_works`), `tests.api`, `from . import impl_tags`, `from .impl import api` | nothing is listed |

---

## HTTP Contract Tests

**File:** `tests/api/test_http_contract.py`

What the frontend relies on outside any one route, pinned on Flask
before the FastAPI migration: status codes, `msg` texts and the headers
a browser needs, not Flask's own bytes. Where the plan's "Accepted
differences" allow two answers, a test accepts both (for example
`Access-Control-Allow-Origin` may be `*` or the origin).

Fixture `user` (module scope): `Test User` logged in once, as a `Login`
(id, name, role, both tokens; `headers` and `refresh_headers`). The
expired token has Test User's id and claims and an `exp` ten seconds
in the past (`mint_token` of `tests/support/tokens.py`); the wrong
signature is Test User's own token with the first character of its
signature changed.

### CORS

| Test | Input | Assertions |
|------|-------|------------|
| `test_preflight_allows_the_frontends_headers` | `OPTIONS /api/works` from `http://localhost:3000` asking for `PUT` with `authorization, content-type, x-csrf-token` | 200; allow-origin is `*` or the origin; the three headers and `PUT` are allowed (or `*`) |
| `test_get_with_origin_has_allow_origin` | `GET /api/countries` with `Origin` | 200 with allow-origin |
| `test_error_answers_have_allow_origin` | 401 (`GET /api/me`, no token), 403 (`GET /api/feedback`, Test User), 404 (`GET /api/nothing_here`), 405 (`DELETE /api/countries`), each with `Origin` | the status, and allow-origin: without it a browser hides the answer from the page |

### Token errors

| Test | Input | Assertions |
|------|-------|------------|
| `test_jwt_error_answers` | `GET /api/me` with: no header; `Basic abc`; `Bearer`; `Bearer abc`; a wrong signature; an expired token; the refresh token. `POST /api/refresh` with the access token | 401 `Missing Authorization Header`; 401 `Missing 'Bearer' type in 'Authorization' header. Expected 'Authorization: Bearer <JWT>'`; 422 `Bad Authorization header. Expected 'Authorization: Bearer <JWT>'`; 422 `Not enough segments`; 422 `Signature verification failed`; 401 `Token has expired` (the frontend refreshes on exactly this); 422 `Only non-refresh tokens are allowed`; 422 `Only refresh tokens are allowed` |
| `test_every_auth_kind_answers_401_with_msg` | one request without a token per auth kind: login `GET /api/me`, refresh `POST /api/refresh`, admin `GET /api/feedback`, self `GET /api/user/1/work/1/ownership`, owner `GET /api/edition/1/antikvaari/prices`, author `PUT /api/antikvaari/prices/1`, inline `PUT /api/editions/1/shorts` | the request is of that kind in `routes.json`; 401; the body has a string `msg` (the frontend calls `msg.includes()` on every 401) |
| `test_every_auth_kind_that_needs_a_token_has_a_case` | the table above and `AUTH_KINDS` | every kind but `public` and `optional` has a request |
| `test_forbidden_messages` | Test User's token on: `GET /api/feedback`; another user's `GET /api/user/{id}/work/1/ownership`; `GET /api/edition/999999999/antikvaari/prices`; `PUT /api/antikvaari/prices/999999999` | 403 and `Toiminto vaatii ylläpitäjän oikeudet`; `Toiminto on sallittu vain omille tiedoille`; `... tai painoksen omistuksen`; `... tai hinnan lisänneen käyttäjän oikeudet` |

### Tokens

| Test | Input | Assertions |
|------|-------|------------|
| `test_access_token_claims_and_lifetime` | Test User's access token, read without verifying | HS256; exactly the claims `csrf`, `exp`, `fresh`, `iat`, `jti`, `nbf`, `sub`, `type`, `is_administrator`, `name`, `role`; `sub` is the id as text; `type` access; `exp - iat` 900; name, role `user`, not an administrator |
| `test_refresh_token_lifetime` | the refresh token | `type` refresh; `exp - iat` 30 days |
| `test_login_answer_keys` | `POST /api/login` as Test User | 200; exactly `access_token`, `refresh_token`, `name`, `role`, `id`; `id` an integer |
| `test_admin_login_marks_the_token` | `POST /api/login` as Test Admin | role `admin`; the token's `is_administrator` is true |
| `test_refresh_answers_with_new_tokens` | `POST /api/refresh` with the refresh token in `Authorization` and `X-CSRF-TOKEN`, body `{"username": "Test User"}` (what the frontend sends) | 200; the same five keys; Test User's id, name and role; the new access token opens `GET /api/me` |
| `test_refresh_gives_tokens_of_the_tokens_user` | the same with `{"username": "Test Admin"}` | 200 with Test User's id, name and role; the new token's `sub` is Test User and it is not an administrator's |
| `test_refresh_without_username_is_401` | the refresh token and `{}` | 401 `api_login: Virheelliset parametrit.` |

### Routing

| Test | Input | Assertions |
|------|-------|------------|
| `test_unknown_path_is_404` | `GET /api/nothing_here` | 404 |
| `test_wrong_method_is_405` | `DELETE /api/countries` | 405 |
| `test_extra_trailing_slash_is_404` | `GET /api/works/` | 404, not a redirect |
| `test_roles_with_and_without_slash` | `GET /api/roles/`; `GET /api/roles` following redirects | both 200 with the same, non-empty JSON |
| `test_head_on_a_get_route` | `HEAD /api/countries` | 200, empty body |
| `test_doubled_slash_in_api_path` | `GET /api//countries` following redirects | 200 with the JSON of `/api/countries` |
| `test_non_ascii_path_parameter` | `/api/filter/countries/itä`, as text and percent-encoded | 200; the names are `['Itävalta']` |
| `test_static_segment_wins_over_parameter` | `/api/issues/sizes`, `/api/tags/types`, `/api/tags/similar` without a token | 200 with paper sizes; 200 with tag types; 401 (admins only). The parameter routes beside them would answer 400 |
| `test_person_awards_numeric_and_text_id` | `/api/people/1943/awarded` (Robert Heinlein), `/api/people/abc/awarded` | 200 with awards (the route of `api_awards`); 400 `Virheellinen tunniste abc.` (the route of `api_people`) |
| `test_tag_import_path_is_not_taken_by_the_tag_route` | `POST /api/work/1/tags/import` without a token | 401 from Kirjasampo's import route, not 405 from `/api/work/<workid>/tags/<tagid>` |

### Static files

| Test | Input | Assertions |
|------|-------|------------|
| `test_static_file_is_served` | `GET /static/css/suomisf.css` | 200; the bytes of `app/static/css/suomisf.css`; `text/css` |
| `test_static_file_with_doubled_slash` | `//static/css/suomisf.css` through `get_raw()` | 200 with the same bytes |
| `test_static_missing_and_traversal_are_404` | `/static/css/none.css`, `/static/../__init__.py`, `/static/css/../../__init__.py` through `get_raw()` (`app/__init__.py` exists) | 404 each |

### Bodies

| Test | Input | Assertions |
|------|-------|------------|
| `test_login_without_json_content_type_is_415` | `POST /api/login` with a form body | 415 |
| `test_login_with_broken_json_is_400` | `POST /api/login` with `{"username": ` as JSON | 400 |
| `test_json_answers_are_application_json` | `GET /api/countries` (200), `GET /api/works/999999999` (404), `GET /api/me` without a token (401) | the status; content type `application/json` |

### Raw paths

**File:** `tests/test_rawpath.py`

| Test | Input | Assertions |
|------|-------|------------|
| `test_get_raw_sends_the_path_as_written` | `//static/css/x.css`, `/static/../x`, `/api//x`, `/api/x` through `get_raw()` to a WSGI application that answers with its `PATH_INFO` | the path comes back unchanged |
| `test_a_client_reads_two_leading_slashes_as_a_host` | the same application, `client.get('//static/css/x.css')` | `/css/x.css`: why `get_raw()` exists |

---

## Network Guard Tests

**File:** `tests/test_netguard.py`

`tests/support/netguard.py` and `tests/support/stubs.py` themselves.
Nothing here uses the network: a refused call never leaves, and where
a call has to pass, a stand-in is put in place of the real function.
`OUTSIDE` is `192.0.2.1`, an address reserved for documentation;
`NO_SUCH_NAME` is `example.invalid`. No database.

Fixture `inner`: a pytest project in a temporary folder that loads the
guard as this suite does (`pytest_plugins`), run in a process of its
own with `runpytest_subprocess()`. `_module()` puts a hand-made module
with a name `fetch` into `sys.modules`.

| Test | Input | Assertions |
|------|-------|------------|
| `test_outside_address_is_refused_and_recorded` | `check_connect` to `192.0.2.1:80` during `tests/x.py::test_x` | `NetworkRefused` saying "stub the call"; one `Attempt` with the target and the test; `NetworkRefused` is an `OSError` |
| `test_name_lookup_is_refused_and_recorded` | `check_lookup('example.invalid')`, `check_connect` to that name | both refused; a `lookup` and a `connect` attempt recorded |
| `test_loopback_and_unix_sockets_pass` | `127.0.0.1`, `localhost`, `::1`, a unix socket; lookups of `localhost`, `None`, `127.0.0.1` and of an outside address written out | nothing refused or recorded |
| `test_is_local` (×14) | names and addresses: `localhost` in three spellings, `127.0.0.1`, `127.8.9.10`, `::1`, `::ffff:127.0.0.1`; `192.0.2.1`, its IPv6-mapped form, `0.0.0.0`, `10.0.0.1`, `example.invalid`, `localhost.example.invalid`, `None` | True for the first seven, False for the rest |
| `test_an_inactive_guard_lets_everything_pass` | `NetGuard(active=False)`, an outside connect and lookup | nothing recorded |
| `test_unreported_hands_each_attempt_out_once` | one refused lookup, `unreported()` twice | the attempt the first time, nothing the second; it stays in `attempts` |
| `test_describe_groups_attempts_by_target` | four attempts on two targets, one outside a test | one line per target with its count and the sorted tests, "(outside a test)" for the one without |
| `test_this_session_runs_behind_the_guard` | this pytest session | `connect`, `connect_ex` and `getaddrinfo` are no longer the originals |
| `test_recorded_attempt_fails_a_test_that_caught_the_error` | inner project: a test that catches the `OSError` of an outside connection, and one that does nothing | 2 passed, 1 error; "refused network use:" names the target and the test |
| `test_attempt_of_a_wider_fixture_fails_its_first_test` | inner project: a module fixture looks a name up, two tests use it | 2 passed, 1 error at teardown of the first test |
| `test_network_marker_turns_the_guard_off` | inner project with a stand-in for the real lookup: a test marked `network` and one not marked, run with `-m "network or not network"` | the marked one reaches the stand-in; the other is refused and gets the error |
| `test_marked_tests_are_skipped_unless_asked_for` | inner project without `addopts`: a marked test and one not marked, no `-m` | 1 passed, 1 skipped with the reason "ask for it with -m network" |
| `test_marker_expression_decides_about_marked_tests` (×3) | the same project with `-m network`, `-m "not network"`, `-m "network or not network"` | 1 passed and 1 deselected for the first two; 2 passed for the third |
| `test_record_mode_lists_attempts_and_fails_no_test` | the first inner project with `SUOMISF_NETGUARD=record` | 2 passed; the section "network attempts (refused)" lists the attempt |
| `test_addopts_leave_network_tests_out` | `tests/pytest.ini` | `addopts` has `-m "not network"`; the marker `network` is declared |
| `test_patch_in_route_modules_sets_every_copy` | hand-made `app.api_zzstub` and `app.web.routers.zzstub` | both get the stub; both have the real one back when the patch is undone |
| `test_patch_in_route_modules_with_one_copy` | only `app.api_zzstub` | it gets the stub |
| `test_patch_in_route_modules_refuses_what_is_not_there` | a module name no route module has; a name the module lacks | `LookupError`; `AttributeError` |

---

## Article Tests

**File:** `tests/api/test_articles.py`

The routes of `app/api_articles.py`, which no test reached before the
FastAPI migration. The answers are today's, also the odd ones.

Fixtures: `admin` (module scope) is Test Admin's `Authorization`
header. `tagged` (module scope) is the first row of `articletag`: an
article with a tag, as (article id, tag id). `spare_tag` is the first
tag that article lacks; the link is deleted after the test, whatever
it did. `NOWHERE` is 999999999. Client: `client`.

| Test | Input | Assertions |
|------|-------|------------|
| `test_article_is_returned` | `GET /api/articles/{id}` of `tagged` | 200; exactly the keys `id`, `title`, `person`, `excerpt`, `author_rel`, `tags`, `issue`; `id` and `title` as in the database; the tag is among `tags` |
| `test_missing_article_is_an_empty_object` | `GET /api/articles/999999999` | 200 and `{}` |
| `test_article_with_a_text_id_is_400` | `GET /api/articles/abc` | 400, `msg` "api_getarticle: Virheellinen tunniste abc." |
| `test_article_tags_are_listed` | `GET /api/articles/{id}/tags` of `tagged` | 200; the ids are those of the article's `articletag` rows; each tag has exactly `id`, `name`, `description`, `type`, `works`, `articles`, `stories` |
| `test_tags_of_a_missing_article_are_an_empty_list` | `GET /api/articles/999999999/tags` | 200 and `[]` |
| `test_article_tags_with_a_text_id_is_400` | `GET /api/articles/abc/tags` | 400, `msg` "api_getarticletags: Virheellinen tunniste abc." |
| `test_tag_is_added_to_an_article_and_removed` | admin: `PUT` then `DELETE /api/articles/{id}/tags/{spare_tag}` | both 200 with body `""`; the tag is listed after the PUT and not after the DELETE |
| `test_tagging_with_a_text_id_is_400` (×4) | admin: PUT and DELETE with `abc` as the article id, and as the tag id | 400, `msg` "Virheellinen tunniste" |
| `test_tag_is_not_added_to_a_missing_article` | admin: `PUT /api/articles/999999999/tags/{tag}` | 400, `msg` "Artikkelia ei löydy" |
| `test_removing_a_tag_the_article_lacks_is_400` | admin: `DELETE` of `spare_tag` | 400, `msg` begins "Tagia ei löydy" |

---

## Pricing Route Tests

**File:** `tests/api/test_pricing_api.py`

The pricing routes that no test reached before the FastAPI migration,
over HTTP. No shop is asked: `requests.get` answers from the pages
recorded in `tests/fixtures/html` (`replay_recorded_pages` of
`tests/support/stubs.py`), the ones `test_scrapers.py` parses, whose
expected values (`SCRAPED`) are used here too. The recording was made
with the query `Asimov Säätiö` (`QUERY`) and one product address per
shop (`PRODUCT_URLS`).

Fixtures: `admin` and `user` (module scope) are the `Authorization`
headers of Test Admin and Test User. `recorded_web` turns the replay
on. `work` is the work called "Säätiö" with the ids of its editions
(`WorkOnSale`). `fetched_rows` is what the fetch route answers for the
recorded Antikka page of that work. `unpriced_edition` is the first
edition without stored prices; the rows a test stores for it are
deleted afterwards. `owner_id` makes Test User own that edition for
the length of a test and is the user's id. `NOWHERE` is 999999999.
Client: `client`.

### GET /api/antikvaari/search (admin)

| Test | Input | Assertions |
|------|-------|------------|
| `test_search_asks_antikvaari_by_default` | `q=Asimov Säätiö` | 200; Antikvaari's recorded product address is among the `url`s; every row has exactly `product_id`, `title`, `author`, `year`, `binding`, `url`, `image`, `available_count` |
| `test_search_asks_the_named_source` | the same with `source=Antikka` | 200; Antikka's recorded address is among the `url`s; every row has those keys and `price` |
| `test_search_without_a_query_is_400` (×2) | no `q`; `q` of one space | 400, `msg` "Pakollinen parametri 'q' puuttuu." |
| `test_search_of_a_source_that_cannot_search_is_400` | `source=Huuto.net` | 400, `msg` "Lähde ei tue hakua" |

### POST /api/work/{work_id}/antikvaari/fetch (admin)

| Test | Input | Assertions |
|------|-------|------------|
| `test_fetch_returns_a_row_for_each_address` | `fetched_rows`: `product_urls` with Antikka's recorded address, `source` "Antikka" | one row with exactly the 28 keys of `FETCHED_KEYS`; `edition_id` is an edition of the work; book id, year, version, binding, title, condition, price, seller and source as `SCRAPED['antikka']` |
| `test_fetch_without_addresses_is_400` | `product_urls: []` | 400, `msg` "Virheellinen pyyntö: 'product_urls' must be a non-empty list" |
| `test_fetch_from_a_source_that_cannot_fetch_is_400` | `source` "Huuto.net" | 400, `msg` "Lähde ei tue hintojen hakua" |
| `test_fetch_for_a_missing_work_is_404` | work 999999999 | 404, `msg` "Work not found" |

### POST /api/edition/{edition_id}/antikvaari/prices (admin or owner) and GET .../prices/count

| Test | Input | Assertions |
|------|-------|------------|
| `test_fetched_rows_are_saved_once` | admin posts `fetched_rows` for `unpriced_edition`, twice | first: 200 with exactly `saved`, `skipped`, `rows`; 1 saved, the row's `status` "saved"; count 0 before and 1 after. Second: 0 saved, 1 skipped with `reason` "unchanged"; count still 1 |
| `test_owner_of_the_edition_saves_rows` | Test User, who owns the edition (`owner_id`), posts `fetched_rows` | 200, 1 saved; the stored row has the user's id, and the book id, price, condition, source and address of the recorded page |
| `test_saving_something_else_than_a_list_is_400` | admin posts `{"rows": []}` | 400, `msg` "Virheellinen pyyntö: body must be a JSON array"; count stays 0 |
| `test_saving_for_a_missing_edition_is_404` | admin posts `fetched_rows` for edition 999999999 | 404, `msg` "Edition not found" |
| `test_count_is_the_number_of_stored_rows` | the first edition that has stored prices | 200 and `{"count": N}` with the number of its rows in `antikvaari_price` |
| `test_count_for_a_missing_edition_is_zero` | edition 999999999 | 200 and `{"count": 0}` |

### GET /api/price-sources (login)

| Test | Input | Assertions |
|------|-------|------------|
| `test_price_sources_say_what_each_can_do` | Test User | 200; the rows of `price_source` in id order; each with exactly `id`, `name`, `has_search`, `has_fetch`; Antikvaari can do both, Huuto.net neither |

### POST /api/prices/scrape-url (login)

| Test | Input | Assertions |
|------|-------|------------|
| `test_scrape_url_returns_the_parsed_page` (×5) | Test User; the recorded product address of antikka, antikvaari, antikvariaatti, kampinkirjakauppa, lukuhetki | 200; `last_updated` is set; the rest equals `SCRAPED` of that shop |
| `test_scrape_url_without_an_address_is_400` (×2) | `{}`; `url` of two spaces | 400, `msg` "url required" |
| `test_scrape_url_of_an_unknown_shop_is_400` | `https://example.invalid/kirja/1` | 400, `msg` "Tunnistamaton lähde" |

---

## Untested Branch Tests

**File:** `tests/api/test_untested_branches.py`

The branches of 36 views that no test ran before the FastAPI migration
(Task 4 of the plan): text where an id belongs, a filter pattern of one
letter, a body that is no JSON, and requests that end in an exception
nothing catches. Each case pins the status and the `msg` of today. The
views read the path and the body themselves, so a port has to keep
these answers; a framework that checked the request first would say
404 or 422.

Fixtures and helpers: `logins` (module scope) logs in Test Admin and
Test User and holds their `Authorization` headers and Test User's id
(`Logins`). A case is a `Refused` (method, path, the expected `msg`,
whose token, the raw body) or an `Unhandled` (the same, with the type
of the exception instead of a `msg`). A body is sent as it is, with
`Content-Type: application/json`. `_msg()` checks the status (400
unless said), the content type `application/json` and that the body has
`msg` and nothing else. `NOWHERE` is 999999999, `BROKEN_JSON` is
`{"data": `, `NOT_UTF8` is the byte `0xFF`, `SUPERSCRIPT_TWO` is
`%C2%B2` (`²`). Client: `client`.

### Text where an id belongs

`test_text_where_an_id_belongs_is_400` (×29): each request is answered
400 with the `msg` of its row.

| Request | Token | `msg` |
|---------|-------|-------|
| `GET /api/editions/abc/work` | | "Virheellinen painos tunniste: abc." |
| `GET /api/filter/alias/abc` | | "Virheellinen tunniste: abc." |
| `GET /api/latest/covers/abc` | | "api_latestcovers: Virheellinen maara abc." |
| `GET /api/person/abc/changes` | | "Virheellinen tunniste: abc." |
| `GET /api/work/abc/changes` | | "Virheellinen tunniste: abc." |
| `DELETE /api/changes/abc` | admin | "Virheellinen tunniste: abc." |
| `GET /api/editions/abc` | | "api_getedition: Virheellinen tunniste abc." |
| `POST /api/editions/abc/copy` | admin | "Virheellinen tunniste abc." |
| `DELETE /api/issues/abc` | admin | "api_deleteissue: Virheellinen tunniste abc." |
| `POST /api/issues/abc/contributors` | admin | "api_updateissuecontributors: Virheellinen tunniste abc." |
| `PUT /api/issues/abc/contributors` | admin | the same |
| `DELETE /api/magazines/abc` | admin | "Virheellinen tunniste abc." |
| `DELETE /api/people/abc` | admin | "Virheellinen tunniste abc." |
| `GET /api/people/abc/articles` | | "Virheellinen tunniste abc." |
| `GET /api/people/abc/issue-contributions` | | "Virheellinen tunniste abc." |
| `GET /api/people/abc/chiefeditor` | | "Virheellinen tunniste abc." |
| `GET /api/people/abc/shorts` | | "Virheellinen tunniste abc." |
| `DELETE /api/publishers/abc` | admin | "Virheellinen tunniste abc." |
| `DELETE /api/pubseries/abc` | admin | "Virheellinen tunniste abc." |
| `GET /api/shorts/abc` | | "api_GetShort: Virheellinen tunniste abc." |
| `DELETE /api/shorts/abc` | admin | "Virheellinen tunniste" |
| `DELETE /api/tags/abc` | admin | "Virheellinen tunniste" |
| `GET /api/works/abc` | | "Virheellinen tunniste: abc." |
| `DELETE /api/works/abc` | admin | "Virheellinen tunniste: abc." |
| `GET /api/works/abc/awards` | | "Virheellinen tunniste: abc." |
| `GET /api/works/shorts/abc` | | "Virheellinen tunniste: abc." |
| `GET /api/worksbyauthor/abc` | | "Virheellinen tunniste: abc." |
| `GET /api/works/read/abc` | | "api_deleteowner: Virheellinen kayttajatunnus abc." |
| `GET /api/works/read/0` | | "api_deleteowner: Virheellinen kayttajatunnus 0." |

The last two name another route in their message: it comes from the
helper that checks the id (`validate_positive_integer_id`).

| Test | Input | Assertions |
|------|-------|------------|
| `test_unread_with_a_bad_work_id_is_400` (×2) | Test User: `DELETE /api/works/{abc, 0}/read/{own id}` | 400, `msg` "api_deleteowner: Virheellinen teosid abc." (or "... teosid 0.") |
| `test_unread_with_a_bad_user_id_is_400` | admin: `DELETE /api/works/999999999/read/abc` (anybody else gets 403 first: the user id of the path has to be their own) | 400, `msg` "api_deleteowner: Virheellinen kayttajatunnus abc." |

### A filter pattern of one letter

| Test | Input | Assertions |
|------|-------|------------|
| `test_filter_pattern_of_one_letter_is_400` (×3) | `GET /api/filter/{languages, countries, tags}/s` | 400, `msg` "Liian lyhyt hakuehto" |

### A body that is no JSON

| Test | Input | Assertions |
|------|-------|------------|
| `test_body_that_is_no_json_is_400` (×15) | admin; each of `BROKEN_JSON`, an empty body and `NOT_UTF8` to: `POST` and `PUT /api/issues/999999999/contributors`, `POST` and `PUT /api/pubseries`, `PUT /api/tags` | 400; `msg` "Virheelliset parametrit.", for the tag "Virheellinen JSON" |
| `test_body_that_is_no_json_is_400_with_the_parsers_words` (×7) | `BROKEN_JSON` and an empty body to `POST /api/works/omnibus` (admin), `POST /api/works/read` and `PUT /api/works/read` (Test User); `BROKEN_JSON` to `POST /api/works/random/incomplete` (no token; without a body it answers 200) | 400; `msg` begins "Virheellinen JSON: " and goes on with the JSON parser's own words, which are not pinned |

### Requests that end in an exception nothing catches

A client gets a 500 for each. Flask in testing mode hands the
exception to the test, so its type is what is pinned (the exact type,
not a subclass), not its words. None is fixed here; they are listed in
the plan under "Found on the way".

`test_request_ends_in_an_exception_nothing_catches` (×18):

| Request | Token | Body | Exception |
|---------|-------|------|-----------|
| `GET /api/works/read/%C2%B2` | | | `ValueError` |
| `DELETE /api/works/%C2%B2/read/999999999` | admin | | `ValueError` |
| `DELETE /api/works/999999999/read/%C2%B2` | admin | | `ValueError` |
| `POST /api/issues/999999999/contributors` | admin | `null` | `TypeError` |
| `PUT /api/issues/999999999/contributors` | admin | `null` | `TypeError` |
| `POST /api/pubseries` | admin | `[]` | `TypeError` |
| `POST /api/pubseries` | admin | `{}` | `KeyError` |
| `PUT /api/pubseries` | admin | `[]` | `TypeError` |
| `PUT /api/pubseries` | admin | `{}` | `KeyError` |
| `PUT /api/tags` | admin | `[]` | `TypeError` |
| `PUT /api/tags` | admin | `{}` | `KeyError` |
| `POST /api/works/omnibus` | admin | `null` | `TypeError` |
| `POST /api/works/read` | Test User | `[]` | `AttributeError` |
| `PUT /api/works/read` | Test User | `[]` | `AttributeError` |
| `POST /api/works/omnibus` | admin | `NOT_UTF8` | `UnicodeDecodeError` |
| `POST /api/works/random/incomplete` | | `NOT_UTF8` | `UnicodeDecodeError` |
| `POST /api/works/read` | Test User | `NOT_UTF8` | `UnicodeDecodeError` |
| `PUT /api/works/read` | Test User | `NOT_UTF8` | `UnicodeDecodeError` |

The first three: `str.isdigit()` accepts `²`, `int()` does not. The
next eleven: the body is JSON, but not of the shape the view goes on
to read. The last four: these views catch broken JSON only, not bytes
that are no text.

### The rest

| Test | Input | Assertions |
|------|-------|------------|
| `test_random_incomplete_with_a_list_for_a_body_is_500` | `POST /api/works/random/incomplete` with the body `[]` | 500, `msg` "Database error occurred" (the implementation catches every exception) |
| `test_new_pubseries_without_a_name_is_400` | admin: `POST /api/pubseries` with `{"data": {}}` | 400, `msg` "PubseriesCreate: Nimi puuttuu." |
| `test_issue_contributors_that_could_not_be_saved_are_500` | admin: `POST /api/issues/999999999/contributors` with `[]`, while `update_issue_contributors` is replaced by a stand-in that returns `False` (`patch_in_route_modules`); a hand-made answer, nothing is saved | 500, `msg` "Kontribuuttorien päivitys epäonnistui."; the stand-in was called once, with the id and the list |

---

## Token Support Tests

**File:** `tests/test_support_tokens.py`

`tests/support/tokens.py` (see **support/** under Test
Infrastructure): a token minted there, without the web framework, is
one the application takes for its own.

Fixtures: `login_answer` (module scope) is what `/api/login` answers
Test User: the real tokens to compare with, and the user's id.
`admin_id` (module scope) is Test Admin's id, read from the database.
`ADMIN_ROUTE` is `GET /api/feedback`. Client: `client`.

| Test | Input | Assertions |
|------|-------|------------|
| `test_minted_token_is_accepted` | `mint_token(admin_id, claims=app_claims('Test Admin', admin=True))` on `GET /api/feedback` | 200 |
| `test_minted_token_of_a_user_is_no_admins` | the same route with `app_claims('Test User')` | 403: it was the claims that let the admin in |
| `test_minted_token_has_the_apps_claims` (×2) | `kind` access and refresh, with `app_claims('Test User')`, against the token of that kind from `/api/login` | the same header; the same claim names; the same type for each value; the same lifetime (`exp` - `iat`); equal values for everything but `iat`, `nbf`, `exp`, `jti`, `csrf` |
| `test_without_claims_only_the_librarys_are_written` | `mint_token(7)` | exactly `csrf`, `exp`, `fresh`, `iat`, `jti`, `nbf`, `sub`, `type`; `sub` is the text "7" |
| `test_claims_reach_the_handler` | `app_claims('Somebody', admin=True)` on `GET /api/me` | 200; `name` "Somebody", `is_admin` true |
| `test_a_claim_given_replaces_the_one_written` | `claims={'fresh': True, 'more': 'x'}` | `fresh` is true, `more` is "x" |
| `test_minted_expired_token_is_refused` | `expires_delta` of -10 s on `GET /api/me` | 401, `msg` "Token has expired" |
| `test_minted_refresh_token_is_taken_by_the_refresh_route` | `kind='refresh'` with Test User's id and claims on `POST /api/refresh` (body `{"username": "Test User"}`) | 200; `id`, `name` and `role` are Test User's |
| `test_minted_refresh_token_is_no_access_token` | `kind='refresh'` on `GET /api/me` | 422, `msg` "Only non-refresh tokens are allowed" |

---

## Session Fixture Tests

**File:** `tests/test_db_session.py`

The `db_session` fixture of `conftest.py`.

Fixture `nothing_left_behind`: asked for before `db_session`, so it is
finished after it; once that session has closed it counts, through a
session of its own, the countries named `MARK` ("db_session test, not
committed") and expects none.

| Test | Input | Assertions |
|------|-------|------------|
| `test_it_is_a_plain_session_on_the_test_database` | `db_session` | an SQLAlchemy `Session` (Flask-SQLAlchemy's scoped session is not one); its database is `suomisf_test` |
| `test_what_it_did_not_commit_is_gone_afterwards` | `nothing_left_behind`, `db_session`: the first country is renamed to `MARK` and flushed, not committed | the session sees the new name, another session does not; after the test no country has it |

---

## Identity Tests

**File:** `tests/test_identity.py`

`app/identity.py`: `current_user_id()` tells the code below the API
layer (`impl_logs.py`, `impl_changes.py`) who is making the request,
so that it need not import the web framework. For now the answer comes
from Flask-JWT-Extended.

Inside a request it is pinned from the outside, whichever framework
answers: the change log tests find each row under the id of the user
who made the change, and `test_change_delete_leaves_trace` reads the
deleter's id in the server log (see **Change Log Tests**). Task 9 of
the migration plan adds `test_current_user_id_in_both_stacks`, which
builds a request in each framework. No fixtures.

| Test | Input | Assertions |
|------|-------|------------|
| `test_nobody_outside_a_request` | `current_user_id()` with no request, as in a script that saves through the impl layer | `None`, and no exception |

---

## Feedback Sender Address Tests

**File:** `tests/api/test_feedback.py`

`POST /api/feedback` counts its send limit (5 messages an hour, 20 a
day) by the sender's address and stores only a hash of it
(`Feedback.ip_hash`, `ip_hash()` of `app/impl_feedback.py`). The
address is read in the API layer, `client_ip()` of
`app/api_feedback.py`: nginx's `X-Real-IP`, else the socket's address.
The file's other tests are not listed here yet.

**Fixtures / helpers:** `client`; `clean` (autouse) empties the
feedback tables before and after each test; `_send(client, body=None,
ip=IP, headers=None, **fields)` posts a message with `X-Real-IP: ip`,
and with `ip=None` sends no such header; `_feedback(id)` reads the
stored row. `IP` is 203.0.113.21, `OTHER_IP` 203.0.113.22 (reserved
for documentation), `SOCKET_IP` 127.0.0.1 (where the test client's own
connection comes from).

| Test | Input | Assertions |
|------|-------|------------|
| `test_the_send_limit` | six messages from `IP`; a seventh with a forged `X-Forwarded-For: 198.51.100.9`; one from `OTHER_IP` | the first five 201, the sixth 429 with the Finnish message; the forged header does not help (429); the other address is counted by itself (201) |
| `test_limit_uses_x_real_ip_before_socket_address` | six messages without `X-Real-IP`; one with an empty `X-Real-IP`; one from `IP` | without the header the first five are 201 and the sixth 429: they are counted under the socket's address, and so is the one with the empty header (429); the message from `IP` is not counted with them (201); the stored hash is `ip_hash(IP)` for it and `ip_hash(SOCKET_IP)` for a message without the header |
