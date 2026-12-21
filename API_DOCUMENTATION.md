# SuomiSF API Documentation

This document provides comprehensive documentation for the SuomiSF (Finnish Science Fiction Bibliography) API endpoints. The API follows RESTful conventions and returns JSON responses.

## Base URL
```
http://www.sf-bibliografia.fi/api
```

## Authentication

Most endpoints that modify data require JWT authentication. Include the token in the Authorization header:
```
Authorization: Bearer <your_jwt_token>
```

## Response Format

All API responses follow this general structure:
```json
{
  "response": <data>,
  "status": <http_status_code>
}
```

Errors (status 400-511) answer `{"msg": <reason>}`. A route may add
fields next to `msg` (the implementation returns a dict with a `msg` key,
which `make_api_error` sends as it is); such routes document them, e.g.
Lisää sovitus' `suggestions` below.

## Endpoints

### Authentication

#### POST /api/login
Log in a user and receive JWT tokens.

**Request Body:**
```json
{
  "username": "string",
  "password": "string"
}
```

**Response:**
```json
{
  "access_token": "string",
  "refresh_token": "string",
  "user": "string",
  "role": "string",
  "id": "number"
}
```

#### POST /api/register
Register a new user account.

**Request Body:**
```json
{
  "username": "string",
  "password": "string",
  "email": "string (optional)"
}
```

The password must be 8 to 128 characters (the same rule applies to
`POST /api/password/reset`). Errors: 400 with `{"msg": ...}` for a
password outside that range; 401 for missing credentials, an existing
username or an email already in use.

#### POST /api/refresh
Refresh an access token using a refresh token.

**Headers:** `Authorization: Bearer <refresh_token>`

**Response:**
```json
{
  "access_token": "string",
  "refresh_token": "string",
  "user": "string",
  "role": "string",
  "id": "number"
}
```

### Front Page Data

#### GET /api/frontpagedata
Get statistics and data for the front page.

**Response:**
```json
{
  "works": "number",
  "editions": "number",
  "magazines": "number",
  "shorts": "number",
  "covers": "number",
  "latest": "array"
}
```

### Works

#### GET /api/works/{workid}
Get detailed information about a specific work.

**Parameters:**
- `workid` (string): The ID of the work

**Response:** Work object with details including title, authors, genres, editions, etc.

#### POST /api/works
Create a new work. Requires admin authentication.

**Request Body:** Work object with required fields

#### PUT /api/works
Update an existing work. Requires admin authentication.

**Request Body:** Work object with updated fields

#### DELETE /api/works/{workid}
Delete a work. Requires admin authentication.

#### GET /api/bookindex
One page of the book index: every work, filtered, sorted and paged on the server, with only what a list row shows. Public.
Used by the new book index page; `POST /api/searchworks` stays as it is for the current page and the book suggestions.

**Query parameters (all optional):**
- `author`, `title`, `orig_title`: from the start of the text (author: name or alternative name of a writer or the real person
  behind a pen name; titles: the start of any word too)
- `origyear_min`, `origyear_max`: the original's publication year
- `printyear_min`, `printyear_max`: any Finnish printing in the range
- `nationality`: a writer's country id
- `type`: comma-separated work type ids (any of them)
- `genre`: comma-separated genre abbreviations (any of them), e.g. `SF,F`
- `initial`: the first letter of the author string, e.g. `L` or `Ä`
- `bookseries`: a book series id (its own works); `covers=1` adds each row's first printing's `cover` (the book series page's Kannet)
- `tag`: a tag id; `tag_similar=1` adds the tags suggested as similar to it (as `GET /api/tags/{id}/similar` lists them), and
  each row then has `matched_tags` (`[{id, name}]`, the tag itself first, then the similar ones best first)
- `sort`: `author` (default; author string, title), `title`, `year` (oldest first), `newest`, `series` (the book series' reading
  order: `bookseriesorder`, then the number), `finnish` (by each work's first Finnish printing); empty years last
- `page` (from 1, default 1), `rows` (50, 100 or 200; default 50)

**Response:** `{"total": int, "page": int, "rows": int, "works": [...]}`. Each work: `id`, `title`, `subtitle`, `orig_title`,
`pubyear`, `author_str`, `type`, `authors` (`id`, `name`, `alt_name`), `real_authors` (the real writers behind a pen name, same
fields), `translators` (of the first printing), `bookseries` (`id`, `name`, `partof` {`id`, `name`} or null; or null),
`bookseriesnum`, `genres` (`id`, `abbr`, `name`), `printings` (count), `first_edition` (`id`, `pubyear`, `publisher` and
`pubseries`, each {`id`, `name`} or null), `editions` (every printing, by laitos and then printing number: `id`, `title`, `pubyear`, `editionnum`, `version`,
`translators` (`id`, `name`, `alt_name`), `publisher` and `pubseries` (each {`id`, `name`} or null), `owned`, `wishlisted`). No covers: the list is text only. A page past the last is an empty list.

`owned` and `wishlisted` are the logged-in user's own marks (from their `userbook` rows); for a visitor, or a missing or
malformed token, they are false and the request still succeeds. An expired token gets 401 `Token has expired`, as on other
endpoints, so the frontend renews it and asks again (access tokens last a minute).
400 for a parameter that can't be used (rows other than 50/100/200, page below 1, unknown sort, non-numeric years or ids,
an initial longer than one letter).

#### GET /api/bookindex/stats
Statistics for a whole book index search, for the new page's "Tilastot tästä hausta" (the paged list no longer loads every
result, so the old panel's counts are made here). Public.

**Query parameters:** the filters of `GET /api/bookindex`; `page`, `rows` and `sort` are ignored.

**Response:** `{"total": int, "genres": [{"abbr", "name", "works"}], "tags": [{"id", "name", "works"}], "tag_count": int}`.
`works` counts the search's works in that genre or with that tag (a work can have several); both lists most works first, then
by name. At most 50 tags; `tag_count` is how many different tags the search's works have in all. 400 for a filter that can't
be used, as on `GET /api/bookindex`.

#### PUT /api/works/{workid}/cover
Set which cover the work page shows. Requires admin authentication.

**Request Body:** `{"image_id": <id> | null}`: the id of an image of one of the
work's printings (`editions[].images[].id`), or `null` to let the page show
the first printing's cover.

**Response:** 200 on success, also when nothing changes; 400 for a bad work or
image id, or an image that isn't a cover of this work; 404 if the work
doesn't exist. A change is logged in the work's change history as the field
*Pääkuva* (old value: the previous cover's printing, or "oletus").

`GET /api/works/{workid}` returns the choice as `cover_image_id` (null = the
default). The column comes from migration 053; deleting the image clears it.

#### GET /api/works/{workid}/awards
Get awards associated with a work.

#### GET /api/works/shorts/{workid}
Get short stories in a work collection.

#### PUT /api/works/shorts
Update short stories in a work collection. Requires admin authentication.

#### POST /api/works/shorts
Add short stories to a work collection. Requires admin authentication.

#### GET /api/worktypes
Get available work types.

#### PUT /api/work/{workid}/tags/{tagid}
Add a tag to a work. Requires admin authentication.

#### DELETE /api/work/{workid}/tags/{tagid}
Remove a tag from a work. Requires admin authentication.

#### POST /api/searchworks
Search for works based on criteria.


Book suggestions use two modes. `random` with `count` (default 10) returns a random sample, `exclude` leaving out ids already
shown. `facets` returns, instead of works, what is still choosable for the filters: `tags` as `{tag id: matching works}`, `genres`,
`nationalities`, `decades` (0 = before 1900) and `lengths` as lists, and `total`, the number of matching works (added 2026-11-28 for
the new suggestions page; the current page ignores it). Tag filters go in `tag_groups`: AND across the groups, OR within one.
### People

#### GET /api/people
Get a list of people with optional filtering.

#### POST /api/people
Create a new person. Requires admin authentication.

#### PUT /api/people
Update an existing person. Requires admin authentication.

#### GET /api/people/
The current people list (PrimeReact's lazy DataTable query string: `first`, `rows`, `page`, `sortField`, `sortOrder`,
`filters_<field>_value` and `filters_<field>_matchMode`). Fixed 2026-11-28: sorting by `workcount` (works in any role) works in
both directions; `filters_roles_value=<role name>` matches people with that role in any work, edition or story; the nationality
sort follows the direction; years and nationality sort with empty values last; a `matchMode` may come before its `value`.

#### GET /api/peopleindex
One page of the people list for the new people list page. Public.

**Query parameters (all optional):** `q` (from the start of a word of the name or the alternative name, so "king" finds
"King, Stephen" but not "Buckingham"), `initial` (the name's first letter), `role` (1 Kirjoittaja, 2 Kääntäjä, 3 Toimittaja,
4 Kansikuva, 5 Kuvittaja: people with that role in any work, edition or story), `nationality` (country id), `born_min`,
`born_max`, `unnamed` (`1` includes records without a name; the page asks for it for admins), `sort` (`name` default, `born`,
`died`, `nationality`, `works`, `stories`, `translations`, `edited`, `covers`, `illustrations`), `dir` (`asc`, `desc`; counts default
to `desc`), `page` (from 1), `rows` (50, 100, 200; default 50). Every sort puts empty values last in both directions.

**Response:** `{"total", "page", "rows", "people": [{"id", "name", "alt_name", "dob", "dod", "nationality": {"id", "name"} | null,
"counts": {"works", "stories", "translations", "edited", "covers", "illustrations"}, "roles": [role ids 1-5]}]}`. The counts are the
record's own contributions: distinct works written (role 1), stories written, works translated (via their editions), works edited,
editions with the person's cover, works illustrated. "Esiintyy" (role 6) is never a role or a count. 400 for a parameter that
can't be used.

#### GET /api/people/{person_id}
Get detailed information about a specific person.

#### DELETE /api/people/{person_id}
Delete a person. Requires admin authentication.

#### GET /api/people/{personid}/adaptations
The person page's Sovitukset (suomisf-ui issue #112): the `GET /api/adaptations` items, in the same shape, connected to
the person: works and short stories they or a pen name of theirs (`alias.realname` = the person) wrote (role
Kirjoittaja; editors, translators and Esiintyy don't count), and book series items with such a work among their
`works`. `[]` when there are none; the listing is built only when one of those works or stories, or a series in the
chain of the works' series, has an adaptation tag, so most people cost a few small queries. Public. 404 for an unknown
person.

#### GET /api/people/{person_id}/articles
Get articles by a person.

#### GET /api/people/{person_id}/awarded
Get awards received by a person.

#### GET /api/people/{personid}/chiefeditor
Get issues where the person was chief editor.

#### GET /api/people/{personid}/shorts
Get short stories by a person.

#### PUT /api/person/{personid}/tags/{tagid}
Add a tag to a person. Requires admin authentication.

#### DELETE /api/person/{personid}/tags/{tagid}
Remove a tag from a person. Requires admin authentication.

#### GET /api/filter/people/{pattern}
Filter people by name pattern.

### Editions

#### GET /api/editions/{editionid}
Get detailed information about a specific edition.

#### POST /api/editions
Create a new edition. Requires admin authentication.

#### PUT /api/editions
Update an existing edition. Requires admin authentication.

#### DELETE /api/editions/{editionid}
Delete an edition. Requires admin authentication.

#### POST /api/editions/{editionid}/images
Upload a cover for an edition (multipart field `file`). Requires admin
authentication. Stores the cover as a JPEG exactly 500 px high, width in proportion
(pixel-area averaging when shrinking, bicubic when enlarging; a JPEG
already 500 px high is kept as is). Only `.jpg`/`.jpeg` names are
accepted. 400 `Kuvaa ei voitu lukea` if the file is not a readable
image; nothing is stored then.

#### DELETE /api/editions/{editionid}/images/{imageid}
Delete an image from an edition. Requires admin authentication.

#### GET /api/editions/{edition_id}/changes
Get change history for an edition.

#### GET /api/editions/{editionid}/owners
Get list of people who own this edition.

#### GET /api/editions/{editionid}/owner/{personid}
Check if a person owns this edition.

#### GET /api/editions/owned/{userid}
Get editions owned by a user.

#### DELETE /api/editions/{editionid}/owner/{personid}
Remove ownership of an edition. Requires admin authentication.

#### POST /api/editions/owner
Add edition ownership. Requires admin authentication.

#### PUT /api/editions/owner
Update edition ownership. Requires admin authentication.

#### GET /api/editions/{editionid}/shorts
Get short stories in an edition.

### Short Stories

#### POST /api/shorts
Create a new short story. Requires admin authentication.

Both `POST` and `PUT` accept `links: [{link, description}]` (migration
060): the story gets exactly these links, rows with an empty `link` are
dropped, a changed list is logged as `Linkit`. After a successful save
the story's new TMDb / Wikidata links are read when it is tagged
elokuva or tv-sarja (Sovitukset), as for a work.

#### PUT /api/shorts
Update an existing short story. Requires admin authentication. See
`POST` for `links`.

#### GET /api/shorts/{shortid}
Get detailed information about a specific short story. Includes
`links: [{id, link, description}]` (oldest first).

#### DELETE /api/shorts/{shortid}
Delete a short story. Requires admin authentication.

#### POST /api/searchshorts
Search for short stories based on criteria.

#### GET /api/shortindex
One page of the short story index for the new index page: every story, filtered, sorted and paged. Public.

**Query parameters (all optional):** `person` (from the start of a word of a contributor's name or alternative name, the real person
behind a pen name too; every role by default), `role` (1 Kirjoittaja, 2 Kääntäjä, 6 Esiintyy: narrows the person), `title`,
`orig_title` (from the start of a word), `year_min`, `year_max` (the story's year), `magazine` (a magazine id: stories in its
issues), `type` (comma-separated story type ids, any of them), `awarded` (`1`), `sort` (`title` default, `author` (first writer),
`year`, `newest`; empty years last), `page` (from 1), `rows` (25, 50; default 50).

**Response:** `{"total", "page", "rows", "shorts": [{"id", "title", "orig_title", "pubyear", "lang": {"id"}, "type": {"id", "name"},
"genres": [{"abbr", "name"}], "contributors": [{"person", "real_person", "role": {"id"}, "description"}], "editions": [{"id",
"pubyear", "work": {"id", "title", "pubyear"}}], "issues": [{"id", "cover_number", "year", "magazine": {"id", "name"}}], "awarded",
"matched_roles" (the searched person's roles in it)}]}`. 400 for a parameter that can't be used.

#### GET /api/shorttypes
Get available short story types.

#### PUT /api/story/{storyid}/tags/{tagid}
Add a tag to a short story. Requires admin authentication. A story
given elokuva or tv-sarja then has its new TMDb / Wikidata links read.

#### DELETE /api/story/{storyid}/tags/{tagid}
Remove a tag from a short story. Requires admin authentication.

### Articles

#### GET /api/articles/{articleid}
Get detailed information about a specific article.

#### GET /api/articles/{articleid}/tags
Get tags associated with an article.

#### PUT /api/articles/{articleid}/tags/{tagid}
Add a tag to an article. Requires admin authentication.

#### DELETE /api/articles/{articleid}/tags/{tagid}
Remove a tag from an article. Requires admin authentication.

### Magazines

#### GET /api/magazines
List every magazine with its type and each issue's `id` and `year`. Public.

#### GET /api/magazines/{magazineid}
Get a magazine with its publisher, type and issues. Public. Also `current_editors` (`[{id, name, alt_name}]`, the Päätoimittaja of
the latest issue that names one, by running count, then year and number) and `current_issue` (`{id, cover_number}` of that issue);
`[]` and `null` when no issue names an editor. 404 for an unknown magazine, 400 for an invalid id.

#### POST /api/magazines
Create a new magazine. Requires admin authentication.

#### PUT /api/magazines
Update an existing magazine. Requires admin authentication.

#### DELETE /api/magazines/{magazineid}
Delete a magazine. Requires admin authentication.

#### GET /api/magazinetypes
Get available magazine types.

### Issues

#### GET /api/issues/{issueid}
Get detailed information about a specific issue. `prev` and `next` are the neighbouring issues' ids by running count (`count`),
and `prev_cover_number` / `next_cover_number` their cover numbers (null when there is none), for the named previous / next.

#### POST /api/issues
Create a new issue. Requires admin authentication.

#### PUT /api/issues
Update an existing issue. Requires admin authentication.

#### DELETE /api/issues/{issueid}
Delete an issue. Requires admin authentication.

#### GET /api/issues/{issueid}/shorts
Get short stories in an issue.

#### PUT /api/issues/shorts
Update short stories in an issue. Requires admin authentication.

#### GET /api/issues/{issueid}/articles
Get articles in an issue.

#### PUT /api/issues/articles
Update articles in an issue. Requires admin authentication.

#### GET /api/issues/{issueid}/tags
Get tags associated with an issue.

#### PUT /api/issue/{issueid}/tags/{tagid}
Add a tag to an issue. Requires admin authentication.

#### DELETE /api/issue/{issueid}/tags/{tagid}
Remove a tag from an issue. Requires admin authentication.

#### GET /api/issues/sizes
Get available issue sizes.

#### POST /api/issues/{issueid}/images
Upload a cover for an issue (multipart field `file`). Requires admin
authentication. Stores the cover as a JPEG exactly 500 px high, width in proportion
(pixel-area averaging when shrinking, bicubic when enlarging; a JPEG
already 500 px high is kept as is). Only `.jpg`/`.jpeg` names are
accepted. 400 `Kuvaa ei voitu lukea` if the file is not a readable
image; nothing is stored then.

#### DELETE /api/issues/{issueid}/images/{imageid}
Delete covers from an issue. Requires admin authentication.

### Awards

#### GET /api/awards
Get list of all awards, by name, with their categories. Each award also has `winner_count` (its `awarded` rows) and `first_year` /
`last_year` (null without winners), for the new award list.

#### GET /api/awards/{award_id}
Get detailed information about a specific award.

#### GET /api/works/{work_id}/awarded
Get awards for a specific work.

#### GET /api/people/{person_id}/awarded
Get awards for a specific person.

#### GET /api/shorts/{short_id}/awarded
Get awards for a specific short story.

#### PUT /api/awards/works/awards
Update work awards. Requires admin authentication.

#### PUT /api/awards/people/awards
Update person awards. Requires admin authentication.

#### GET /api/awards/type/{award_type}
Get awards by type.

#### GET /api/awards/categories/{award_type}
Get award categories by type.

#### GET /api/awards/categories/{award_id}
Get categories for a specific award.

#### GET /api/awards/filter/{filter}
Filter awards by criteria.

#### POST /api/awarded
Create award assignment. Requires admin authentication.

### Publishers

#### GET /api/publishers
Get list of publishers.

#### GET /api/publisherindex
The light publisher list for the new list page: every publisher, ordered by name, without its editions (GET /api/publishers
returns every edition of every publisher for the current page).

**Response:** `{"total": int, "publishers": [...]}`. Each publisher: `id`, `name`, `fullname`, `editions` (count), `first_year`
and `last_year` (null without editions), `magazines` (`id`, `name`, `issues`: the number of issues), ordered by name.

#### POST /api/publishers
Create a new publisher. Requires admin authentication.

#### PUT /api/publishers
Update an existing publisher. Requires admin authentication.

#### GET /api/publishers/{publisherid}/summary
The new publisher page's header and tables: `id`, `name`, `fullname`, `description`, `links` (`link`, `description`), `editions`
and `works` (counts), `first_year`, `last_year`, `series` (`id`, `name`, `editions`, `first_year`, `last_year`, by name) and
`magazines` (`id`, `name`, `type`, `issues`, `first_year`, `last_year`) and `genres` (`abbr`, `name`, `works`: distinct works the publisher
has published in the genre, most first). 400 for a non-numeric id, 404 for an unknown one.

#### GET /api/publishers/{publisherid}/editions
One page of the publisher's editions for the new publisher page (a publisher publishes editions, so the page lists them, not works).

**Query parameters** (all optional): `q` (from the start of a word of the author's name, the edition's or work's title or the original
title), `year_min`, `year_max` (the edition's year), `genre` (a genre's abbreviation: the editions of works in it), `first=1` (only first editions: laitos 1 or none, printing 1), `sort` (`oldest` default, `newest`, `title` (the title the row shows: the work's when the edition's is empty), `author`), `page` (from 1),
`rows` (50, 100 or 200; default 100).

**Response:** `{"total": int, "page": int, "rows": int, "editions": [...], "own": {"editions": int, "wishlisted": int} | null}`.
`own` counts the logged-in user's owned and wishlisted editions among all that the filters select (every page); null for a visitor.
Each edition: `id`, `title`, `subtitle`, `pubyear`,
`version`, `editionnum`, `pubseries` ({`id`, `name`} or null), `pubseriesnum`, `translators` (`id`, `name`, `alt_name`), `work`
(`id`, `title`, `orig_title`, `pubyear`, `author_str`, `type`, `authors`, `genres`, `bookseries` ({`id`, `name`, `partof`} or null),
`bookseriesnum`), `cover` (`image_src`, `thumb_src` or null),
`owned`, `wishlisted` (the logged-in user's own marks; an expired token gets 401 `Token has expired` so the frontend renews it).
400 for a parameter that can't be used, 404 for an unknown publisher.

#### GET /api/publishers/{publisherid}
Get detailed information about a specific publisher.

#### DELETE /api/publishers/{publisherid}
Delete a publisher. Requires admin authentication.

#### GET /api/filter/publishers/{pattern}
Filter publishers by name pattern.

### Book Series

#### GET /api/bookseries
Get list of book series.

#### GET /api/bookseriesindex
Every book series for the new list page, without works: `[{"id", "name" (trimmed), "orig_name", "partof": {"id", "name"} | null,
"authors": [{"id", "name", "alt_name"}] (up to 3 writers of its own works), "works" (its own), "first_year", "last_year" (the
originals' years)}]` by name. 200 kB, where `GET /api/bookseries` sends every work (4.4 MB). Public.

#### GET /api/bookseries/{bookseriesid}/summary
A series' facts for the new series page: `{"id", "name", "orig_name", "description", "links", "partof", "authors", "works" (its own),
"sub_works" (in subseries at any depth), "first_fi_year" (the first Finnish printing of its works), "publishers": [{"id", "name",
"works"}] (of the works' first printings, up to 3), "genres": [{"abbr", "name", "works"}], "subseries": [{"id", "name", "orig_name",
"works", "sub_works", "first_year", "last_year"}] (oldest first), "tags": [{"id", "name", "type": {"id", "name"}}] (by name)}`.
The books come from `GET /api/bookindex?bookseries=<id>`. 400 for a
bad id, 404 for an unknown series. Public.

#### POST /api/bookseries
Create a new book series. Requires admin authentication.

Both `POST` and `PUT` accept `tags: [{id}|{name}]` like the story save: the series gets exactly these tags, a tag with no id
(or id 0) is created (type Aihe) unless the name exists. A changed list is logged as `Asiasanat`.

#### PUT /api/bookseries
Update an existing book series. Requires admin authentication. See `POST` for `tags`.

#### GET /api/bookseries/{bookseriesid}
Get detailed information about a specific book series. Includes `tags: [{id, name, type}]`.

#### PUT /api/bookseries/{seriesid}/tags/{tagid}
Add a tag to a book series (harmless if it is there). Requires admin authentication. 400 for a bad id, 404 for an unknown
series or tag. Logged.

#### DELETE /api/bookseries/{seriesid}/tags/{tagid}
Remove a tag from a book series. Requires admin authentication. 400 for a bad id or if the series lacks the tag. Logged.

#### DELETE /api/bookseries/{bookseriesid}
Delete a book series. Requires admin authentication.

#### Book series adaptations (Sovitukset)
The series' own films and TV series, mirroring the work routes
`/api/works/{id}/adaptations…` (full descriptions in `app/api_adaptations.py`):
- `GET /api/bookseries/{id}/adaptations`: the series' lines (tagged elokuva / tv-sarja), `via` null, built as its item on
  `GET /api/adaptations`: the own links of its tagged works, sub-series works and tagged sub-series join its lines (one
  film, one look), and a line holding a link of a tagged series above it is left to that series. Public. 404 for an
  unknown series.
  Its item on `GET /api/adaptations` has `cover` (`{image_src, thumb_src}` or null, as a work item's): the cover of the
  series' first book that has one (lowest pubyear, then `bookseriesorder`, then id; sub-series included), from the
  same source as the work items' (the chosen cover, else the earliest edition's first cover); the listing's query
  count stays fixed.
- `POST /api/bookseries/{id}/adaptations/wikidata` (Lisää sovitus): `{qid, save}`; links and the tag go to the series,
  logged in its history.
- `GET /api/bookseries/{id}/adaptations/edit`: edit data; `work_count` counts the works of the series and its sub-series
  and works with their own links to the adaptation.
- `PUT /api/bookseries/{id}/adaptations`: `{key, links, overrides}`; 409 for a line no longer on the series.
- `POST /api/bookseries/{id}/adaptations/remove`: `{key, remove_tag}`; 409 as above.

Lisää sovitus (`POST /api/{works,bookseries,shorts}/{id}/adaptations/wikidata`)
given an item that is no film or series (a book or story; also a
Wikipedia article whose item is one) answers 400
`{"msg", "suggestions": [{"qid", "label", "year", "kind"}]}`: the films and
TV series among the item's derivative works (Wikidata P4969), read in one
batched request, at most 10, in the item's order; `label` Finnish, else
English; `year` a film's first publication, a series' start, or null;
`kind` "elokuva" or "tv-sarja". `msg` is "<label> (<qid>) ei ole elokuva
eikä sarja." plus " Siihen perustuvat:" when there are suggestions, or
the reader's own text ("ei elokuva eikä sarja: …") when the item has no
label or there is no item. `suggestions` is `[]` when there are none or
they could not be read (the refusal stays the same).

All but the first require admin authentication. A work's edit data includes the lines it inherits from its series:
each link has `inherited` (a series or story holds it, also when the work holds it too) and `own` (the work holds it),
the line `via` (the form locks the details whenever it is set); a work save or remove changes only the work's own links
(400 "Kirjasarjan linkkejä muokataan kirjasarjan sivulla." for a link only the series holds dropped or changed, or for
overrides that differ from those the line had before the save on a line with a `via` before or after the save, also
when the work holds every link of it; such a save writes no overrides; a link both hold may be dropped, which removes the work's copy; a new line's link the series already has is not copied; 409 for a remove of a
line with none of the work's own links). Lisää sovitus on a work that already shows the film through its series (a line with a `via`) answers
`existing` with nothing to add, `inherited: true` and `via` (the series or story; both are `false` / null otherwise).

#### Short story adaptations (Sovitukset)
A story's own films and TV series, mirroring the book series routes
(full descriptions in `app/api_adaptations.py`):
- `GET /api/shorts/{id}/adaptations`: the story's lines as its
  Sovitukset listing item has them: its own links, its collections' own
  links (tagged collections) and their series chains' links; a line
  joined with a series' line is left to the series; `[]` for a story
  not tagged elokuva / tv-sarja. Public. 404 for an unknown story.
- `POST /api/shorts/{id}/adaptations/wikidata` (Lisää sovitus):
  `{qid, save}`; links and the tag go to the story, logged in its
  history.
- `GET /api/shorts/{id}/adaptations/edit`: edit data, the story's own
  lines only (every link `inherited` false, `own` true).
- `PUT /api/shorts/{id}/adaptations`: `{key, links, overrides}`; 400
  for a story without the tag; 409 for a line no longer on the story.
- `POST /api/shorts/{id}/adaptations/remove`: `{key, remove_tag}`; 409
  as above.

All but the first require admin authentication; 404 for an unknown
story.

Every collection containing a tagged story (`work_shortstory`: a work
any edition of which contains it) shows the story's lines:
`GET /api/works/{id}/adaptations` lines then may have
`via: {kind: "story", id, name: <story title>}` (a series owning a link
of the line wins: `via` is the nearest series, else the story, else
null). The collection needs no tag of its own for these. In the work's
edit data such links are `inherited`; a work save that drops or changes
one, or changes the overrides of such a line, answers 400 "Novellin
linkkejä muokataan novellin sivulla.". `work_count` counts collections
reached through a story. `GET /api/adaptations` lists story items:
`{owner_kind: "story", id, title, pubyear, authors: [name], author_str (the names joined
with " & ", as `Work.author_str`), genres:
[{abbr, name}], collections: [{id, title, pubyear}], lines}`; a
collection's work item drops the lines whose `via` is a story (the
story item carries them, with the collection's own links of the same
item), and a line holding both a series' and a story's link is listed
on the series item (with the story's link).

#### GET /api/filter/bookseries/{pattern}
Filter book series by name pattern.

### Publication Series

#### GET /api/pubseries
Get list of publication series.

#### GET /api/pubseriesindex
Every publisher series for the new list page, without editions: `[{"id", "name" (trimmed), "publisher": {"id", "name"},
"editions", "first_year", "last_year"}]` by name. 42 kB, where `GET /api/pubseries` sends every edition (4 MB). Public.

#### GET /api/pubseries/{pubseriesid}/summary
A series' facts for the new series page: `{"id", "name", "description", "links": [{"link", "description"}], "publisher": {"id",
"name"}, "editions", "first_year", "last_year", "numbered" (any book has a series number), "genres": [{"abbr", "name", "works"}]
(distinct works, most first), "authors": [{"id", "name", "alt_name", "editions"}] (the 10 writers with the most books)}`. 400 for a
bad id, 404 for an unknown series. Public.

#### GET /api/pubseries/{pubseriesid}/editions
One page of a series' editions, in the rows of `GET /api/publishers/{id}/editions`. **Query parameters (all optional):** `sort`
(`series` default: by series number when the series is numbered, books without a number after them, otherwise by year; `author`,
`title`, `oldest`, `newest`), `page`, `rows` (50, 100, 200; default 100) and the publisher endpoint's `q`, `year_min`, `year_max`,
`genre`, `first`. **Response:** `{"total", "page", "rows", "numbered", "editions": [...], "own"}`. The logged-in user's owned and
wishlisted marks as on the publisher endpoint. 400 for a parameter that can't be used, 404 for an unknown series.

#### POST /api/pubseries
Create a new publication series. Requires admin authentication.

#### PUT /api/pubseries
Update an existing publication series. Requires admin authentication.

#### DELETE /api/pubseries/{pubseriesid}
Delete a publication series. Requires admin authentication.

#### GET /api/filter/pubseries/{pattern}
Filter publication series by name pattern.

### Tags

#### GET /api/tags
Get list of all tags.

#### GET /api/tagsquick
Get a quick list of tags, with `workcount`, `articlecount`, `storycount` and `seriescount` (book series).

#### GET /api/tagindex
One group of the tag list for the new tag list page, with counts and no works. Public.

**Query parameters (all optional):** `type` (tag type id, default 2 Alagenre; a tag without a type counts as Aihe, 1),
`letter` (initial A–Ö, or `0` for any other first character, e.g. "1800-luku"), `q` (part of the name, any case; overrides
`letter`), `sort` (`name`, default, or `count`, most first), `unused` (`1` includes tags with nothing linked; the page asks for
them for admins only).

**Response:** `{"types": [{"id", "name", "count"}], "tags": [{"id", "name", "count", "seriescount"}]}`. `types` lists every group in tab order
(2, 3, 1, 4, 5, 6, 7) with how many tags it has for this `q` and `unused` (not the letter). A tag's `count` is its works, stories,
magazine articles and book series together; `seriescount` is the book series alone. A tag used only by a series is used, so it
is listed without `unused`. 400 for an unknown type, a letter that isn't one character of A–Ö or `0`,
or an unknown sort.

#### POST /api/tags
Create a new tag. Requires admin authentication.

#### GET /api/tags/{tag_id}
Get detailed information about a specific tag. `bookseries` is `[{id, name}]`, the series with the tag, by name.
A tag used by a book series can't be deleted (400); merging moves the series to the kept tag.

#### GET /api/tags/form/{tag_id}
Get tag form data.

#### PUT /api/tags
Update an existing tag. Requires admin authentication.

#### DELETE /api/tags/{tagid}
Delete a tag. Requires admin authentication.

#### GET /api/filter/tags/{pattern}
Filter tags by name pattern.

#### POST /api/tags/{source_id}/merge/{target_id}
Merge two tags. Requires admin authentication.

#### GET /api/tags/types
Get available tag types.

### Users

#### GET /api/users
Get list of users.

#### GET /api/users/{userid}
Get detailed information about a specific user.

#### GET /api/users/{userid}/books
One page of a user's collection, wishlist or read list for the new profile page. Public (anyone can see a user's lists, decided).

**Query parameters (all optional):** `list` (`owned` default, `wishlist`, `read`), `q` (part of the title, author, publisher or
the user's note), `condition` (comma-separated condition ids 1–5, the collection), `opinion` (`1`, `0`, `-1` or `none`, the read
list), `sort` (`author` default, `title`, `year`, `newest`; `condition` for the collection, best first), `page` (from 1), `rows` (25,
50; default 25).

**Response:** `{"total", "page", "rows", "list", "counts": {"owned", "wishlist", "read"}, "books": [...]}`: collection and wishlist
rows as `GET /api/editions/owned/{id}` gives them (with `best_price`, `match_quality`, `has_linked_products` for the page's rows),
read rows as `GET /api/works/read/{id}`. A collection page is 9 kB, where the current endpoint sends the whole collection (333 kB).
400 for a parameter that can't be used, 404 for an unknown user.

#### GET /api/users/{userid}/stats/genres
Get genre statistics for a user.

### Countries

#### GET /api/countries
Get list of countries.

#### GET /api/filter/countries/{pattern}
Filter countries by name pattern.

### Roles

#### GET /api/roles
Get list of all roles.

#### GET /api/roles/{target}
Get roles for a specific target.

### Changes

#### GET /api/work/{workid}/changes
Get change history for a work.

#### GET /api/person/{personid}/changes
Get change history for a person.

#### GET /api/changes
Get list of all changes.


#### GET /api/changefeed
The change log as a feed of days for the new changes page. Public; user names for admins only (decided 2026-11-23), and no old
values (the history dialog has them). An expired token gets 401 so the frontend renews it.

**Query parameters (all optional):** `period` (days back, default 30), `q` (part of the object's name), `type` (comma-separated
table names `Teos`, `Painos`, `Asiasana`, `Henkilö`, or `muut` for the rest), `action` (`lisatty`, `muutettu`, `poistettu`),
`userid` (admins only), `days` (days with changes in one page, default 3), `before` (`YYYY-MM-DD`: the days older than this).

**Response:** `{"total", "per_day": [{"date", "count"}] (the whole period, newest first), "days": [{"date", "count", "items":
[{"table_name", "table_id", "object_name", "action", "fields" (joined, in order), "count" (log rows), "time" (the latest),
"work_id" (for a work or a printing: the history dialog's work), "user" (admins: {"id", "name"})}]}], "next_before" (the
`before` for the next page, or null), "users" (admins: the users with changes in the period)}`. Items group a day's rows by object,
action and user. The first page is about 100 kB, where `GET /api/changes` sends every row of the period (1.9 MB). 400 for a
parameter that can't be used.

#### GET /api/searchhits
The site search with the facts the menu's search box and the results page show (full-text search, `search_with_fts`).

**Query parameters:** `q` (the term, 3 characters or more), `titles` (`1`: names and titles only), `limit` (1-500, default 50).

**Response:** `{"total", "counts": {type: n}, "hits": [...]}`; `total` and `counts` cover every hit, `hits` the best `limit`. Each hit
has `id`, `type`, `header`, `author`, `description`, `score`, `img` and: `year` and `kind` (the work
type for works and printings, the story type for stories), `editors` (works and printings: the editors, for an anthology without an
author), `img` (a cover thumbnail: the work's chosen cover or its first printing's, the printing's or the issue's), `dob` and `dod`
(people). An issue without a title gets the magazine's name and number (`Portti 2/2001`). 400 for a short term or a bad limit.

#### GET /api/latesteditions
The newest printings first, one page at a time, for the new latest additions page: `page`, `rows` (20 or 50; default 20).
**Response:** `{"total", "page", "rows", "editions": [...]}` in the rows of `GET /api/publishers/{id}/editions`, each with its
`publisher` too. 400 for a bad page or rows. The other tabs use `GET /api/bookindex`, `/api/shortindex` and `/api/peopleindex`
with `sort=added` (the newest record first) and `rows=20`.
#### DELETE /api/changes/{changeid}
Delete a change record. Requires admin authentication.

### Wishlist

#### GET /api/editions/{editionid}/wishlist
Get wishlist status for an edition.

#### PUT /api/editions/{editionid}/wishlist/{userid}
Add edition to user's wishlist.

#### DELETE /api/editions/{editionid}/wishlist/{userid}
Remove edition from user's wishlist.

#### GET /api/editions/{editionid}/wishlist/{userid}
Check if edition is in user's wishlist.

#### GET /api/editions/wishlist/{userid}
Get user's complete wishlist.

### Utility Endpoints

#### GET /api/bindings
Get available binding types.

#### GET /api/genres
Get list of genres.

#### GET /api/filter/languages/{pattern}
Filter languages by pattern.

#### GET /api/filter/linknames/{pattern}
Filter link names by pattern.

#### GET /api/latest/covers/{count}
Get latest covers added to the database.

## Error Handling

The API uses standard HTTP status codes:

- `200` - Success
- `400` - Bad Request
- `401` - Unauthorized
- `403` - Forbidden
- `404` - Not Found
- `500` - Internal Server Error

Error responses include a message describing the error:
```json
{
  "code": 400,
  "message": "Error description"
}
```

## Rate Limiting

No explicit rate limiting is currently implemented, but please be respectful with API usage.

## Data Formats

### Dates
All dates are in ISO 8601 format: `YYYY-MM-DD`

### IDs
All entity IDs are integers unless otherwise specified.

### Text
All text fields support UTF-8 encoding and may contain Finnish characters.
