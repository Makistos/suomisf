""" Sovitukset routes: the adaptations listing and one work's adaptations.

Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.
"""

from flask import Response, request

from app import app
from app.api_helpers import make_api_response
from app.api_jwt import jwt_admin_required
from app.impl_adaptations import (adaptation_listing, remove_work_adaptation, save_work_adaptation,
                                  wikidata_adaptation, work_adaptations, work_adaptations_edit)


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
    ("film", "tv" or null), title_fi, orig_title, year_start, year_end,
    running, directors, channels, links ({source, url}), read (false for
    an item not read yet or that failed, and for an IMDb-only line) and
    tmdb_data (the details came from TMDb: show the TMDb credit).
    """
    return make_api_response(adaptation_listing())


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
    tagged elokuva or tv-sarja; the work needs no tag of its own for
    these. Links of the same item are joined into one line whoever owns
    them. Each line has via: {kind: "bookseries", id, name} for the
    nearest series owning one of its links, null for the work's own
    line. In /api/adaptations via is always null.
    """
    return make_api_response(work_adaptations(workid))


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
    and stored as a row, which makes the link an adaptation link. Answers qid, kind, title_fi, orig_title, year_start,
    year_end, running, directors, channels, existing (the work already has
    this adaptation by its Wikipedia, Wikidata, TMDb or IMDb link), links_to_add
    ({source, url}, only those the work lacks), tag_to_add ("elokuva",
    "tv-sarja" or null) and saved. 400: bad id or address, or not a film or
    series;
    502: Wikidata did not answer.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(wikidata_adaptation(workid, str(body.get('qid') or ''), bool(body.get('save'))))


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
    work_count (works showing the adaptation through that row). Every line
    (also in the public routes) has overridden (the field names typed by
    hand) and target ({source, source_id}: the row its overrides go to).
    """
    return make_api_response(work_adaptations_edit(workid))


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
    every stored variant); a new Wikipedia article is read at once.
    @apiBody {Object} [overrides] The complete set of fields typed by hand
    (kind "film"/"tv"/null, title_fi, orig_title, directors [], channels [],
    year_start, year_end, running); {} returns every field to the source.
    Stored on the line's own row, so every work showing it sees them.
    @apiDescription Answers the edit data as GET .../adaptations/edit.
    400: a bad link or field (the message names it), an article that is not
    a film or series, a work without the elokuva / tv-sarja tag; 409: the
    line is no longer on the work; 502: Wikipedia did not answer.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(save_work_adaptation(workid, body))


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
    details and overrides stay for other works. Answers the edit data as
    GET .../adaptations/edit. 409: the line is no longer on the work.
    """
    body = request.get_json(silent=True) or {}
    return make_api_response(remove_work_adaptation(workid, body))
