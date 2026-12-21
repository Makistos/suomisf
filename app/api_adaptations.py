""" Sovitukset routes: the adaptations listing and the adaptations of
one work, book series or short story.

Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.
"""

from flask import Response, request

from app import app
from app.api_helpers import make_api_response
from app.api_jwt import jwt_admin_required
from app.impl_adaptations import (adaptation_listing, adaptations_edit,
                                  owner_adaptations, person_adaptations,
                                  remove_adaptation, save_adaptation,
                                  wikidata_adaptation)


@app.route('/api/adaptations', methods=['get'])
def api_adaptations() -> Response:
    """
    @api {get} /api/adaptations Sovitukset
    @apiName Get Adaptations
    @apiGroup Adaptation
    @apiPermission none
    @apiDescription Works tagged elokuva or tv-sarja that have TMDb,
    Wikidata or IMDb links, or a Wikipedia article stored as a film or
    series (other Wikipedia links are ordinary links), each with id, title, pubyear, author_str,
    genres ({abbr, name}), bookseries ({id, name} or null), cover
    ({image_src, thumb_src} or null) and lines: one per adaptation with
    key ("tmdb:movie/841", "wikipedia:fi:Dyyni_(vuoden_1984_elokuva)",
    "wikidata:Q114819", "imdb:tt0087182"), kind
    ("film", "tv", "ep" for one episode of a series, or null), title_fi,
    orig_title, series (an episode's series name, else null), year_start, year_end,
    running, directors, channels, links ({source, url}), read (false for
    an item not read yet or that failed, and for an IMDb-only line) and
    tmdb_data (the details came from TMDb: show the TMDb credit).
    Every item has owner_kind: "work" (the fields above) or "bookseries":
    a book series tagged elokuva or tv-sarja with adaptation links, with
    id, name, genres (its works', each once), authors (its works'
    author_str, each once; the first is the first work's, for sorting),
    years (its works' pubyears, each once), works ([{id, title, pubyear}]
    of the series and every sub-series, in series order: bookseriesorder,
    sub-series after the series' own works, by their first year), cover
    (as a work's: the cover of the first book in the series that has
    one: the series' own books before its sub-series', then
    bookseriesorder (0, outside the numbering, with the unnumbered after
    the numbered), then pubyear, then id; null when none has one) and lines. No line is listed twice: an item lists only
    the lines that are its own (via null). A work's line joined with a line of
    its series chain is listed on that series' item instead, a sub-series' line
    joined with its parent's on the parent's item, and an item without
    own lines is left out. A series item's lines are built in one pass
    over its own links, its tagged parent series' links, its tagged
    sub-series' links and the links of its tagged works (sub-series'
    too), and are the lines that hold a
    link of the series and join no parent series' line: a line moved off
    a work row keeps that work's links and data here; the links of the
    tagged stories in those works are in the pass too.
    owner_kind "story": a short story tagged elokuva or tv-sarja with
    adaptation lines, with id, title, pubyear, authors (the names of its
    own authors), author_str (those names joined with " & ", as
    Work.author_str), genres (storygenre, {abbr, name}), collections
    ([{id, title, pubyear}]: the works any edition of which contains it,
    by year) and lines. Its lines are built over its own links, its
    collections' own links (tagged collections) and their tagged series
    chains', and are those holding a link of the story: a collection's
    line joined with the story's is listed on the story item, not on
    the collection's work item. A line holding both a series' and a
    story's link is the series' (as its via on the work page).
    """
    return make_api_response(adaptation_listing())


@app.route('/api/people/<int:personid>/adaptations', methods=['get'])
def api_person_adaptations(personid: int) -> Response:
    """
    @api {get} /api/people/:id/adaptations Henkilön sovitukset
    @apiName Get Person Adaptations
    @apiGroup Adaptation
    @apiPermission none
    @apiDescription The /api/adaptations items connected to one person,
    in the same shape: works and short stories the person or a pen name
    of theirs (alias.realname = the person) wrote (role Kirjoittaja;
    editors, translators and Esiintyy don't count), and book series
    items with such a work among their works. [] when there are none:
    the listing is built only when one of those works or stories, or a
    series in the chain of the works' series, has an adaptation tag.
    @apiParam {Number} id Person's id.
    @apiSuccess {Object[]} items As in /api/adaptations.
    @apiError (404) NotFound "Henkilöä ei löydy." for an unknown id.
    """
    return make_api_response(person_adaptations(personid))


@app.route('/api/works/<int:workid>/adaptations', methods=['get'])
def api_work_adaptations(workid: int) -> Response:
    """
    @api {get} /api/works/:id/adaptations One work's adaptations
    @apiName Get Work Adaptations
    @apiGroup Adaptation
    @apiPermission none
    @apiDescription The work's adaptation lines as in /api/adaptations
    (an empty list for a work without any). 404 for an unknown work.
    Besides its own lines (when the work is tagged elokuva or tv-sarja)
    the work shows the lines of its book series and every parent series
    tagged elokuva or tv-sarja, and of every short story in it (any
    edition) tagged so; the work needs no tag of its own for these.
    Links of the same item are joined into one line whoever owns them.
    Each line has via: {kind: "bookseries", id, name} for the nearest
    series owning one of its links, else {kind: "story", id, name: the
    story's title} for a story owning one (the first in the work's
    story order), null for the work's own line. In /api/adaptations via
    is always null.
    """
    return make_api_response(owner_adaptations('work', workid))


@app.route('/api/works/<int:workid>/adaptations/wikidata', methods=['post'])
@jwt_admin_required()  # type: ignore
def api_work_adaptation_wikidata(workid: int) -> Response:
    """
    @api {post} /api/works/:id/adaptations/wikidata Lisää sovitus
    @apiName Add Work Adaptation From Wikidata
    @apiGroup Adaptation
    @apiPermission admin
    @apiBody {String} qid Wikidata id or address of a film or series
    (Q114819), or the address of its Finnish or English Wikipedia article.
    @apiBody {Boolean} [save=false] false: preview only; true: add the links and tag.
    @apiDescription Reads the item (details; Finnish, else English,
    Wikipedia article; TMDb, IMDb, Elonet and Internet Archive ids). The
    article is linked instead of the item (the item when it has neither)
    and stored as a row, which makes the link an adaptation link. Answers qid, kind, title_fi, orig_title, series, year_start,
    year_end, running, directors, channels, existing (the work already has
    this adaptation by its Wikipedia, Wikidata, TMDb or IMDb link), links_to_add
    ({source, url}, only those the work lacks), tag_to_add ("elokuva",
    "tv-sarja" or null), saved, inherited and via. A film the work
    already shows through its series (a line with a via: it holds a
    series' or story's link, also one the work holds too) is existing
    with nothing to add (no links, no tag),
    inherited true and via the series (or story); otherwise inherited is
    false and via null.
    400: bad id or address ({msg}), or not a film or series: {msg,
    suggestions: [{qid, label, year, kind: "elokuva" | "tv-sarja" |
    "tv-jakso"}]}, the films, series and episodes based on the item (its derivative works, at most
    10; [] when none or unread);
    502: Wikidata did not answer.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(wikidata_adaptation(
        'work', workid, str(body.get('qid') or ''), bool(body.get('save'))))


@app.route('/api/works/<int:workid>/adaptations/edit', methods=['get'])
@jwt_admin_required()  # type: ignore
def api_work_adaptations_edit(workid: int) -> Response:
    """
    @api {get} /api/works/:id/adaptations/edit Muokkaa sovituksia: data
    @apiName Get Work Adaptations For Editing
    @apiGroup Adaptation
    @apiPermission admin
    @apiDescription The work's adaptation lines as in /api/works/:id/adaptations,
    each also with source_data (kind, title_fi, orig_title, directors,
    channels, year_start, year_end, running as the sources give them),
    overrides (the fields typed by hand on the line's own row) and
    work_count (works showing the adaptation through that row: their own
    links, their series chain's or their stories'). Every line
    (also in the public routes) has overridden (the field names typed by
    hand) and target ({source, source_id}: the row its overrides go to).
    The lines the work inherits from its series and stories are
    included, with via as in the public route; each link has inherited
    (true: a series or story holds it, also when the work holds it too)
    and own (true: the work holds it). The form locks the details of a
    line whose via is set.
    """
    return make_api_response(adaptations_edit('work', workid))


@app.route('/api/works/<int:workid>/adaptations', methods=['put'])
@jwt_admin_required()  # type: ignore
def api_work_adaptation_save(workid: int) -> Response:
    """
    @api {put} /api/works/:id/adaptations Muokkaa sovituksia: save a line
    @apiName Save Work Adaptation
    @apiGroup Adaptation
    @apiPermission admin
    @apiBody {String} [key] The line's key ("tmdb:movie/841"); null adds a new line.
    @apiBody {String[]} links The line's links (at least one), each a TMDb,
    Wikipedia (fi/en), Wikidata, IMDb, Elonet or Internet Archive address.
    They replace the line's links on the work (removed addresses go in
    every stored variant; a link the series holds too may be dropped:
    the work's copy goes); a new Wikipedia article is read at once.
    @apiBody {Object} [overrides] The complete set of fields typed by hand
    (kind "film"/"tv"/"ep"/null, title_fi, orig_title, series (an episode's
    series), directors [], channels [],
    year_start, year_end, running); {} returns every field to the source.
    Stored on the line's own row, so every work showing it sees them.
    @apiDescription Answers the edit data as GET .../adaptations/edit.
    Only the work's own links of the line are replaced: a link only its
    series holds is ignored when unchanged; a body that drops or changes
    one, or (on a line with a via before or after the save: it holds a
    series' link, also one the work holds too) overrides that differ
    from those the line had before the save, answers 400; such a save
    writes no overrides. 400
    "Kirjasarjan linkkejä muokataan kirjasarjan sivulla." (from a story:
    "Novellin linkkejä muokataan novellin sivulla.").
    400: a bad link or field (the message names it), an article that is not
    a film or series, a work without the elokuva / tv-sarja tag; 409: the
    line is no longer on the work; 502: Wikipedia did not answer.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(save_adaptation('work', workid, body))


@app.route('/api/works/<int:workid>/adaptations/remove', methods=['post'])
@jwt_admin_required()  # type: ignore
def api_work_adaptation_remove(workid: int) -> Response:
    """
    @api {post} /api/works/:id/adaptations/remove Muokkaa sovituksia: remove a line
    @apiName Remove Work Adaptation
    @apiGroup Adaptation
    @apiPermission admin
    @apiBody {String} key The line's key.
    @apiBody {Boolean} [remove_tag=false] Also remove the elokuva / tv-sarja
    tag when no line is left.
    @apiDescription Removes the line's links from this work only; the shared
    details and overrides stay for other works, and links the work inherits
    from its series stay. Answers the edit data as
    GET .../adaptations/edit. 409: the line is no longer on the work, or
    none of its links is the work's own.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(remove_adaptation('work', workid, body))


@app.route('/api/bookseries/<int:seriesid>/adaptations', methods=['get'])
def api_bookseries_adaptations(seriesid: int) -> Response:
    """
    @api {get} /api/bookseries/:id/adaptations One series' adaptations
    @apiName Get Bookseries Adaptations
    @apiGroup Adaptation
    @apiPermission none
    @apiDescription The series' adaptation lines (when it is tagged
    elokuva or tv-sarja), shaped as in /api/works/:id/adaptations with via
    null and built as its item on /api/adaptations: the own links of its
    tagged works, its sub-series' works and its tagged sub-series join
    its lines; a line holding a link of a tagged parent series is that
    series' and not included. An empty list for a series without any.
    404 for an unknown series.
    """
    return make_api_response(owner_adaptations('bookseries', seriesid))


@app.route('/api/bookseries/<int:seriesid>/adaptations/wikidata',
           methods=['post'])
@jwt_admin_required()  # type: ignore
def api_bookseries_adaptation_wikidata(seriesid: int) -> Response:
    """
    @api {post} /api/bookseries/:id/adaptations/wikidata Lisää sovitus
    (series)
    @apiName Add Bookseries Adaptation From Wikidata
    @apiGroup Adaptation
    @apiPermission admin
    @apiBody {String} qid As in POST /api/works/:id/adaptations/wikidata.
    @apiBody {Boolean} [save=false] false: preview only; true: add.
    @apiDescription As POST /api/works/:id/adaptations/wikidata, for a
    book series: the links are added to the series (logged in its
    history), tag_to_add is the tag the series gets, existing looks at the
    series' own links. Same answers and errors; 404 for an unknown series.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(wikidata_adaptation(
        'bookseries', seriesid, str(body.get('qid') or ''),
        bool(body.get('save'))))


@app.route('/api/bookseries/<int:seriesid>/adaptations/edit',
           methods=['get'])
@jwt_admin_required()  # type: ignore
def api_bookseries_adaptations_edit(seriesid: int) -> Response:
    """
    @api {get} /api/bookseries/:id/adaptations/edit Muokkaa sovituksia:
    data (series)
    @apiName Get Bookseries Adaptations For Editing
    @apiGroup Adaptation
    @apiPermission admin
    @apiDescription As GET /api/works/:id/adaptations/edit, for the
    series' own lines (every link inherited false and own true, via
    null). work_count
    counts every work showing the adaptation: the works of the series and
    its sub-series, and works with links of their own to it. 404 for an
    unknown series.
    """
    return make_api_response(adaptations_edit('bookseries', seriesid))


@app.route('/api/bookseries/<int:seriesid>/adaptations', methods=['put'])
@jwt_admin_required()  # type: ignore
def api_bookseries_adaptation_save(seriesid: int) -> Response:
    """
    @api {put} /api/bookseries/:id/adaptations Muokkaa sovituksia: save a
    line (series)
    @apiName Save Bookseries Adaptation
    @apiGroup Adaptation
    @apiPermission admin
    @apiBody {String} [key] The line's key; null adds a new line.
    @apiBody {String[]} links The line's links, as for a work.
    @apiBody {Object} [overrides] The fields typed by hand, as for a work.
    @apiDescription As PUT /api/works/:id/adaptations, for a book series:
    the links are the series' links (logged in its history), the
    overrides show on every work of the series. 400 also for a series
    without the elokuva / tv-sarja tag; 404 for an unknown series; 409:
    the line is no longer on the series.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(save_adaptation('bookseries', seriesid, body))


@app.route('/api/bookseries/<int:seriesid>/adaptations/remove',
           methods=['post'])
@jwt_admin_required()  # type: ignore
def api_bookseries_adaptation_remove(seriesid: int) -> Response:
    """
    @api {post} /api/bookseries/:id/adaptations/remove Muokkaa sovituksia:
    remove a line (series)
    @apiName Remove Bookseries Adaptation
    @apiGroup Adaptation
    @apiPermission admin
    @apiBody {String} key The line's key.
    @apiBody {Boolean} [remove_tag=false] Also remove the series'
    elokuva / tv-sarja tag when no line is left.
    @apiDescription As POST /api/works/:id/adaptations/remove, for a book
    series: removes the line's links from the series (logged in its
    history); its works stop showing it, works' own links stay. 409: the
    line is no longer on the series.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(remove_adaptation('bookseries', seriesid, body))


@app.route('/api/shorts/<int:storyid>/adaptations', methods=['get'])
def api_story_adaptations(storyid: int) -> Response:
    """
    @api {get} /api/shorts/:id/adaptations One short story's adaptations
    @apiName Get Story Adaptations
    @apiGroup Adaptation
    @apiPermission none
    @apiDescription The story's lines as its Sovitukset listing item
    has them: its own links, its collections' own links (tagged
    collections) and their series chains' links, shaped as in
    /api/works/:id/adaptations. A line joined with a series' line is
    left to the series. An empty list for a story not tagged elokuva or
    tv-sarja. 404 for an unknown story. (/edit lists the story's own
    lines only.)
    """
    return make_api_response(owner_adaptations('story', storyid))


@app.route('/api/shorts/<int:storyid>/adaptations/wikidata',
           methods=['post'])
@jwt_admin_required()  # type: ignore
def api_story_adaptation_wikidata(storyid: int) -> Response:
    """
    @api {post} /api/shorts/:id/adaptations/wikidata Lisää sovitus
    (story)
    @apiName Add Story Adaptation From Wikidata
    @apiGroup Adaptation
    @apiPermission admin
    @apiBody {String} qid As in POST /api/works/:id/adaptations/wikidata.
    @apiBody {Boolean} [save=false] false: preview only; true: add.
    @apiDescription As POST /api/works/:id/adaptations/wikidata, for a
    short story: the links are added to the story (logged in its
    history), tag_to_add is the tag the story gets, existing looks at the
    story's own links. Same answers and errors; 404 for an unknown story.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(wikidata_adaptation(
        'story', storyid, str(body.get('qid') or ''),
        bool(body.get('save'))))


@app.route('/api/shorts/<int:storyid>/adaptations/edit', methods=['get'])
@jwt_admin_required()  # type: ignore
def api_story_adaptations_edit(storyid: int) -> Response:
    """
    @api {get} /api/shorts/:id/adaptations/edit Muokkaa sovituksia: data
    (story)
    @apiName Get Story Adaptations For Editing
    @apiGroup Adaptation
    @apiPermission admin
    @apiDescription As GET /api/works/:id/adaptations/edit, for the
    story's own lines (every link inherited false and own true, via
    null); work_count counts the collections showing the adaptation
    (through the story or links of their own). 404 for an unknown
    story.
    """
    return make_api_response(adaptations_edit('story', storyid))


@app.route('/api/shorts/<int:storyid>/adaptations', methods=['put'])
@jwt_admin_required()  # type: ignore
def api_story_adaptation_save(storyid: int) -> Response:
    """
    @api {put} /api/shorts/:id/adaptations Muokkaa sovituksia: save a
    line (story)
    @apiName Save Story Adaptation
    @apiGroup Adaptation
    @apiPermission admin
    @apiBody {String} [key] The line's key; null adds a new line.
    @apiBody {String[]} links The line's links, as for a work.
    @apiBody {Object} [overrides] The fields typed by hand, as for a work.
    @apiDescription As PUT /api/works/:id/adaptations, for a short story:
    the links are the story's links (logged in its history). 400 also
    for a story without the elokuva / tv-sarja tag; 404 for an unknown
    story; 409: the line is no longer on the story.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(save_adaptation('story', storyid, body))


@app.route('/api/shorts/<int:storyid>/adaptations/remove',
           methods=['post'])
@jwt_admin_required()  # type: ignore
def api_story_adaptation_remove(storyid: int) -> Response:
    """
    @api {post} /api/shorts/:id/adaptations/remove Muokkaa sovituksia:
    remove a line (story)
    @apiName Remove Story Adaptation
    @apiGroup Adaptation
    @apiPermission admin
    @apiBody {String} key The line's key.
    @apiBody {Boolean} [remove_tag=false] Also remove the story's
    elokuva / tv-sarja tag when no line is left.
    @apiDescription As POST /api/works/:id/adaptations/remove, for a
    short story: removes the line's links from the story (logged in its
    history). 404 for an unknown story; 409: the line is no longer on
    the story.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(remove_adaptation('story', storyid, body))
