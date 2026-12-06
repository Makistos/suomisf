"""
Sovitukset: book series own adaptation links. A save of a series (or a tag
added to it) reads the new TMDb/Wikidata links of a series tagged elokuva or
tv-sarja, like a work save does; the daily job reads the unread ones.

Readers are stand-ins (no network). The series and rows these tests make are
removed afterwards.
"""

import pytest
from sqlalchemy import text

import app.impl_adaptations as impl
from app.adaptation_sources import AdaptationReadError
from app.orm_decl import Adaptation
from app.route_helpers import new_session

from .test_adaptations import Readers, admin_client  # noqa: F401

PREFIX = 'Sovsarjatesti'
TMDB = 'https://www.themoviedb.org/tv/99999931-test'
WIKIPEDIA = 'https://fi.wikipedia.org/wiki/Sovsarjatesti_(sarja)'
SOURCE_IDS = ('tv/99999931',)
TV_TAG = 424


def _sql(sql, **params):
    session = new_session()
    try:
        session.execute(text(sql), params)
        session.commit()
    finally:
        session.close()


def _clean():
    p = PREFIX + '%'
    _sql('DELETE FROM suomisf.bookseriestag WHERE bookseries_id IN '
         '(SELECT id FROM suomisf.bookseries WHERE name LIKE :p)', p=p)
    _sql('DELETE FROM suomisf.bookserieslink WHERE bookseries_id IN '
         '(SELECT id FROM suomisf.bookseries WHERE name LIKE :p)', p=p)
    _sql("DELETE FROM suomisf.log WHERE table_name = 'Kirjasarja' "
         'AND object_name LIKE :p', p=p)
    _sql('DELETE FROM suomisf.bookseries WHERE name LIKE :p', p=p)
    _sql('DELETE FROM suomisf.adaptation WHERE source_id = ANY(:ids)',
         ids=list(SOURCE_IDS))


@pytest.fixture
def clean():
    _clean()
    yield
    _clean()


def _rows():
    session = new_session()
    return {r.source_id: r for r in session.query(Adaptation).filter(
        Adaptation.source_id.in_(SOURCE_IDS)).all()}


def _create(client, links, tags):
    resp = client.post('/api/bookseries', data={'data': {
        'name': f'{PREFIX} {len(links)}{len(tags)}',
        'links': [{'link': u, 'description': 't'} for u in links],
        'tags': tags}})
    assert resp.status_code == 201, resp.data
    return int(resp.data)


def test_series_save_reads_new_links_when_tagged(
        admin_client, clean, monkeypatch):  # noqa: F811
    readers = Readers()
    monkeypatch.setattr(impl, 'default_readers', readers)
    _create(admin_client, [TMDB], [{'id': TV_TAG}])
    assert readers.calls == [('tmdb', 'tv/99999931')]
    assert _rows()['tv/99999931'].error is None


def test_untagged_series_reads_nothing(
        admin_client, clean, monkeypatch):  # noqa: F811
    readers = Readers()
    monkeypatch.setattr(impl, 'default_readers', readers)
    sid = _create(admin_client, [TMDB, WIKIPEDIA], [])
    assert readers.calls == [] and _rows() == {}
    # Adding the tag reads the link, but never the Wikipedia article.
    assert admin_client.put(
        f'/api/bookseries/{sid}/tags/{TV_TAG}').status_code == 200
    assert readers.calls == [('tmdb', 'tv/99999931')]


def test_series_save_survives_reader_error(
        admin_client, clean, monkeypatch):  # noqa: F811
    def down(sid):
        raise AdaptationReadError('down')
    monkeypatch.setattr(impl, 'default_readers', Readers(tmdb=down))
    sid = _create(admin_client, [TMDB], [{'id': TV_TAG}])
    assert admin_client.put('/api/bookseries', data={'data': {
        'id': sid, 'description': 'x'}}).status_code == 200
    assert _rows()['tv/99999931'].error == 'down'


def test_job_reads_unread_series_links(clean, monkeypatch):
    from app.orm_decl import Bookseries, BookseriesLink, BookseriesTag
    session = new_session()
    series = Bookseries(name=PREFIX + ' job')
    session.add(series)
    session.commit()
    session.add_all([BookseriesTag(bookseries_id=series.id, tag_id=TV_TAG),
                     BookseriesLink(bookseries_id=series.id, link=TMDB)])
    session.commit()
    assert ('tmdb', 'tv/99999931') in impl.unread_links(session)


def test_owner_object_kinds(clean):
    session = new_session()
    assert impl.owner_object(session, 'work', 2949).id == 2949
    assert impl.owner_object(session, 'work', 0) is None
    assert impl.owner_object(session, 'bookseries', 0) is None
    story = session.execute(text(
        'SELECT id FROM suomisf.shortstory LIMIT 1')).scalar()
    obj = impl.owner_object(session, 'story', story)
    assert obj.id == story and impl._parsed_links(obj) == []
