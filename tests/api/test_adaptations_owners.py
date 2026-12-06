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


# --- Inheritance: a work shows its series chain's adaptations ----------
# Series 364 (Siilon saaga) and its works 3097 (Siilo, tagged tv-sarja)
# and 3098 (Siirros, untagged) come from the dump; the tag and links given
# to them here are removed afterwards. Other series and works are made
# here with the PREFIX name.

SILO = 364
SILO_TMDB = 'https://www.themoviedb.org/tv/125988'
SILO_WIKIPEDIA_ID = 'en:Silo_(TV_series)'
SILO_WIKIPEDIA = 'https://en.wikipedia.org/wiki/Silo_(TV_series)'
SILO_IDS = ('tv/125988', SILO_WIKIPEDIA_ID)


def _clean_inherited():
    _sql('DELETE FROM suomisf.bookseriestag WHERE bookseries_id = :s '
         'AND tag_id = :t', s=SILO, t=TV_TAG)
    _sql('DELETE FROM suomisf.bookserieslink WHERE bookseries_id = :s '
         'AND link = ANY(:u)', s=SILO, u=[SILO_WIKIPEDIA, SILO_TMDB])
    _sql('DELETE FROM suomisf.worklink WHERE work_id IN (3097, 3272) '
         'AND link = :u', u=SILO_TMDB)
    _sql('DELETE FROM suomisf.adaptation WHERE source_id = ANY(:ids)',
         ids=list(SILO_IDS))
    p = PREFIX + '%'
    _sql('DELETE FROM suomisf.work WHERE title LIKE :p', p=p)
    _sql('UPDATE suomisf.bookseries SET parent_id = NULL '
         'WHERE name LIKE :p', p=p)


@pytest.fixture
def inherited():
    """ No Silo rows may exist before: the cleanup removes them. """
    session = new_session()
    assert session.query(Adaptation).filter(
        Adaptation.source_id.in_(SILO_IDS)).count() == 0
    session.close()
    _clean_inherited()
    _clean()
    yield
    _clean_inherited()
    _clean()


def _silo_rows():
    """ The TMDb row and the series' English article row of the same
    item (the article row knows the TMDb id). """
    session = new_session()
    common = {'kind': 'tv', 'orig_title': 'Silo', 'year_start': 2023,
              'running': True, 'channels': ['Apple TV+'],
              'directors': []}
    session.add_all([
        Adaptation(source='tmdb', source_id='tv/125988', ext_ids={},
                   **common),
        Adaptation(source='wikipedia', source_id=SILO_WIKIPEDIA_ID,
                   tmdb_id='tv/125988', ext_ids={}, **common)])
    session.commit()
    session.close()


def _tag_series(series_id, link):
    _sql('INSERT INTO suomisf.bookseriestag (bookseries_id, tag_id) '
         'VALUES (:s, :t)', s=series_id, t=TV_TAG)
    _sql('INSERT INTO suomisf.bookserieslink (bookseries_id, link) '
         'VALUES (:s, :u)', s=series_id, u=link)


def _new_series(name, parent_id=None):
    from app.orm_decl import Bookseries
    session = new_session()
    series = Bookseries(name=f'{PREFIX} {name}', parent_id=parent_id)
    session.add(series)
    session.commit()
    sid = series.id
    session.close()
    return sid


def _new_work(series_id):
    from app.orm_decl import Work
    session = new_session()
    work = Work(title=f'{PREFIX} teos', bookseries_id=series_id)
    session.add(work)
    session.commit()
    wid = work.id
    session.close()
    return wid


def _api_lines(client, work_id):
    resp = client.get(f'/api/works/{work_id}/adaptations')
    assert resp.status_code == 200, resp.data
    return resp.json


def test_untagged_work_shows_series_adaptation(
        admin_client, inherited):  # noqa: F811
    _silo_rows()
    _tag_series(SILO, SILO_TMDB)
    tags = admin_client.get('/api/works/3098').json['tags']
    assert not {t['id'] for t in tags} & set(impl.ADAPTATION_TAGS)
    lines = _api_lines(admin_client, 3098)
    assert [ln['key'] for ln in lines] == ['tmdb:tv/125988']
    assert lines[0]['via'] == {'kind': 'bookseries', 'id': SILO,
                               'name': 'Siilon saaga'}
    assert lines[0]['links'] == [{'source': 'tmdb', 'url': SILO_TMDB}]


def test_subseries_work_inherits_parent_series(
        admin_client, inherited):  # noqa: F811
    _silo_rows()
    parent = _new_series('ylä')
    child = _new_series('ala', parent_id=parent)
    _tag_series(parent, SILO_TMDB)
    lines = _api_lines(admin_client, _new_work(child))
    assert [ln['key'] for ln in lines] == ['tmdb:tv/125988']
    assert lines[0]['via'] == {'kind': 'bookseries', 'id': parent,
                               'name': f'{PREFIX} ylä'}


def test_same_film_own_and_series_one_line(
        admin_client, inherited):  # noqa: F811
    tags = admin_client.get('/api/works/3097').json['tags']
    assert {t['id'] for t in tags} & set(impl.ADAPTATION_TAGS)
    _silo_rows()
    _sql('INSERT INTO suomisf.worklink (work_id, link) VALUES (3097, :u)',
         u=SILO_TMDB)
    _tag_series(SILO, SILO_WIKIPEDIA)
    lines = _api_lines(admin_client, 3097)
    assert len(lines) == 1
    assert lines[0]['key'] == 'tmdb:tv/125988'
    assert lines[0]['links'] == [
        {'source': 'tmdb', 'url': SILO_TMDB},
        {'source': 'wikipedia', 'url': SILO_WIKIPEDIA}]
    assert lines[0]['via']['kind'] == 'bookseries'
    assert lines[0]['via']['id'] == SILO


def test_parent_cycle_terminates(admin_client, inherited):  # noqa: F811
    _silo_rows()
    a = _new_series('a')
    b = _new_series('b', parent_id=a)
    _sql('UPDATE suomisf.bookseries SET parent_id = :b WHERE id = :a',
         a=a, b=b)
    _tag_series(b, SILO_TMDB)
    work_id = _new_work(a)
    from app.orm_decl import Work
    session = new_session()
    chain = impl.series_chain(session, session.get(Work, work_id))
    assert [s.id for s in chain] == [a, b]
    session.close()
    lines = _api_lines(admin_client, work_id)
    assert [ln['via']['id'] for ln in lines] == [b]


def test_untagged_series_gives_nothing(
        admin_client, inherited):  # noqa: F811
    _silo_rows()
    _sql('INSERT INTO suomisf.bookserieslink (bookseries_id, link) '
         'VALUES (:s, :u)', s=SILO, u=SILO_TMDB)
    assert _api_lines(admin_client, 3098) == []


def test_existing_work_lines_unchanged(
        admin_client, inherited):  # noqa: F811
    """ Work 3272 (tagged elokuva) has no series: its own line is as
    before, with via None. """
    _silo_rows()
    _sql('INSERT INTO suomisf.worklink (work_id, link) VALUES (3272, :u)',
         u=SILO_TMDB)
    assert admin_client.get('/api/works/3272').json['bookseries'] is None
    assert _api_lines(admin_client, 3272) == [{
        'key': 'tmdb:tv/125988', 'kind': 'tv', 'title_fi': None,
        'orig_title': 'Silo', 'year_start': 2023, 'year_end': None,
        'running': True, 'directors': [], 'channels': ['Apple TV+'],
        'links': [{'source': 'tmdb', 'url': SILO_TMDB}], 'read': True,
        'tmdb_data': True, 'overridden': [],
        'target': {'source': 'tmdb', 'source_id': 'tv/125988'},
        'via': None}]
