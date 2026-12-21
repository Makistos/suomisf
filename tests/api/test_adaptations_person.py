"""
Sovitukset on the person page: GET /api/people/<id>/adaptations lists the
/api/adaptations items connected to the person: works and stories they (or
a pen name of theirs) wrote, and book series with such a work (suomisf-ui
issue #112, plan docs/ui-redesign/implementation/
2026-12-21-person-adaptations.md).

People in the dump: Frank Herbert 1960 (work 2949 Dyyni, series 620),
Emmi Itäranta 2109 (work 3272), Stephen King 2286 (story 935), Barry
Unsworth 1 (works, none tagged, no pen names). Readers are stand-ins; the
rows these tests add are removed afterwards.
"""

import pytest
from sqlalchemy import text

import app.impl_adaptations as impl
from app.route_helpers import new_session

from .test_adaptations import (DUNE_TMDB, Readers, _set_links,  # noqa: F401
                               admin_client, restore)

HERBERT, ITARANTA, KING, UNSWORTH = 1960, 2109, 2286, 1
DUNE, DUNE_SERIES, RITA = 2949, 620, 935
ELOKUVA = 401
STORY_TMDB = 'https://www.themoviedb.org/movie/99999941-test'


def _sql(sql, **params):
    session = new_session()
    try:
        session.execute(text(sql), params)
        session.commit()
    finally:
        session.close()


def _items(client, person):
    resp = client.get(f'/api/people/{person}/adaptations')
    assert resp.status_code == 200, resp.json
    return [(i['owner_kind'], i['id']) for i in resp.json]


@pytest.fixture
def dune_linked(admin_client, restore, monkeypatch):  # noqa: F811
    """ Dyyni (2949, tagged elokuva) linked to the 1984 film. """
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, DUNE, [DUNE_TMDB])


@pytest.fixture
def extra_rows():
    """ Removes the alias and contributor rows a test adds. """
    def clean():
        _sql('DELETE FROM suomisf.alias WHERE alias = :a AND realname = :r',
             a=HERBERT, r=ITARANTA)
        _sql('DELETE FROM suomisf.workcontributor WHERE work_id = :w '
             'AND person_id = :p', w=DUNE, p=ITARANTA)
    clean()
    yield
    clean()


def test_person_lists_own_tagged_work(admin_client, dune_linked):  # noqa: F811
    assert ('work', DUNE) in _items(admin_client, HERBERT)
    assert ('work', DUNE) not in _items(admin_client, ITARANTA)
    own = next(i for i in admin_client.get(
        f'/api/people/{HERBERT}/adaptations').json if i['id'] == DUNE)
    listed = next(i for i in admin_client.get('/api/adaptations').json
                  if i['owner_kind'] == 'work' and i['id'] == DUNE)
    assert own == listed


def test_pen_name_works_listed(admin_client, dune_linked,  # noqa: F811
                               extra_rows):
    # Herbert as a pen name of Itäranta: his works are hers too
    _sql('INSERT INTO suomisf.alias (alias, realname) VALUES (:a, :r)',
         a=HERBERT, r=ITARANTA)
    assert ('work', DUNE) in _items(admin_client, ITARANTA)


def test_co_author_lists_shared_work(admin_client, dune_linked,  # noqa: F811
                                     extra_rows):
    _sql('INSERT INTO suomisf.workcontributor (work_id, person_id, '
         'role_id) VALUES (:w, :p, 1)', w=DUNE, p=ITARANTA)
    assert ('work', DUNE) in _items(admin_client, HERBERT)
    assert ('work', DUNE) in _items(admin_client, ITARANTA)


def test_editor_role_not_listed(admin_client, dune_linked,  # noqa: F811
                                extra_rows):
    _sql('INSERT INTO suomisf.workcontributor (work_id, person_id, '
         'role_id) VALUES (:w, :p, 3)', w=DUNE, p=ITARANTA)
    assert ('work', DUNE) not in _items(admin_client, ITARANTA)


@pytest.fixture
def dune_series():
    """ Series 620 tagged elokuva and linked to the 1984 film. """
    def clean():
        _sql('DELETE FROM suomisf.bookseriestag WHERE bookseries_id = :s '
             'AND tag_id = :t', s=DUNE_SERIES, t=ELOKUVA)
        _sql('DELETE FROM suomisf.bookserieslink WHERE bookseries_id = :s '
             'AND link = :u', s=DUNE_SERIES, u=DUNE_TMDB)
    clean()
    _sql('INSERT INTO suomisf.bookseriestag (bookseries_id, tag_id) '
         'VALUES (:s, :t)', s=DUNE_SERIES, t=ELOKUVA)
    _sql('INSERT INTO suomisf.bookserieslink (bookseries_id, link) '
         'VALUES (:s, :u)', s=DUNE_SERIES, u=DUNE_TMDB)
    yield
    clean()


def test_series_item_by_its_works(admin_client, dune_linked,  # noqa: F811
                                  dune_series):
    assert ('bookseries', DUNE_SERIES) in _items(admin_client, HERBERT)
    assert ('bookseries', DUNE_SERIES) not in _items(admin_client, ITARANTA)


@pytest.fixture
def rita_linked():
    """ Story 935 (King) tagged elokuva with a (never read) TMDb link. """
    def clean():
        _sql('DELETE FROM suomisf.storylink WHERE shortstory_id = :s '
             'AND link = :u', s=RITA, u=STORY_TMDB)
        _sql('DELETE FROM suomisf.storytag WHERE shortstory_id = :s '
             'AND tag_id = :t', s=RITA, t=ELOKUVA)
    clean()
    _sql('INSERT INTO suomisf.storylink (shortstory_id, link) '
         'VALUES (:s, :u)', s=RITA, u=STORY_TMDB)
    _sql('INSERT INTO suomisf.storytag (shortstory_id, tag_id) '
         'VALUES (:s, :t)', s=RITA, t=ELOKUVA)
    yield
    clean()


def test_story_by_its_author(admin_client, rita_linked):  # noqa: F811
    assert ('story', RITA) in _items(admin_client, KING)
    assert ('story', RITA) not in _items(admin_client, HERBERT)


def test_person_without_tagged_works_skips_listing(
        admin_client, monkeypatch):  # noqa: F811
    def no_listing(session):
        raise AssertionError('the listing was built')
    monkeypatch.setattr(impl, '_listing_items', no_listing)
    assert _items(admin_client, UNSWORTH) == []


def test_unknown_person_404(admin_client):  # noqa: F811
    assert admin_client.get(
        '/api/people/99999999/adaptations').status_code == 404
