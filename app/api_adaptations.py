""" Sovitukset routes: the adaptations listing and one work's adaptations.

Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.
"""

from flask import Response

from app import app
from app.api_helpers import make_api_response
from app.impl_adaptations import adaptation_listing, work_adaptations


@app.route('/api/adaptations', methods=['get'])
def api_adaptations() -> Response:
    """
    @api {get} /api/adaptations Sovitukset
    @apiName Get Adaptations
    @apiGroup Adaptation
    @apiPermission none
    @apiDescription Works tagged elokuva or tv-sarja that have TMDb,
    Wikidata or IMDb links, each with id, title, pubyear, author_str,
    genres ({abbr, name}), bookseries ({id, name} or null), cover
    ({image_src, thumb_src} or null) and lines: one per adaptation with
    key ("tmdb:movie/841", "wikidata:Q114819", "imdb:tt0087182"), kind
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
    """
    return make_api_response(work_adaptations(workid))
