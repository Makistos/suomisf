"""
Sovitukset: book series own adaptation links. A save of a series (or a tag
added to it) reads the new TMDb/Wikidata links of a series tagged elokuva or
tv-sarja, like a work save does; the daily job reads the unread ones.

Readers are stand-ins (no network). The series and rows these tests make are
removed afterwards.
"""

import json
import os

import pytest
from sqlalchemy import text

import app.impl_adaptations as impl
from app.adaptation_sources import (AdaptationData, AdaptationReadError,
                                    NotAnAdaptation, read_derived,
                                    read_wikidata, read_wikipedia)
from app.orm_decl import Adaptation
from app.thumbnails import thumb_src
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
        'orig_title': 'Silo', 'series': None, 'year_start': 2023, 'year_end': None,
        'running': True, 'directors': [], 'channels': ['Apple TV+'],
        'links': [{'source': 'tmdb', 'url': SILO_TMDB}], 'read': True,
        'tmdb_data': True, 'overridden': [],
        'target': {'source': 'tmdb', 'source_id': 'tv/125988'},
        'via': None}]


# --- Series routes and the work editor with inherited links (Task 5) ---
# Every series, work and row here is made by the test (PREFIX names, the
# OWN_IDS source ids) and removed afterwards.

S_TMDB_ID = 'tv/99999932'
S_TMDB = 'https://www.themoviedb.org/tv/99999932'
S_IMDB_ID = 'tt99999931'
S_IMDB = 'https://www.imdb.com/title/tt99999931/'
S_OTHER_IMDB = 'https://www.imdb.com/title/tt99999932/'
S_WIKI_ID = 'en:Sovsarjatesti_(TV_series)'
S_WIKI = 'https://en.wikipedia.org/wiki/Sovsarjatesti_(TV_series)'
S_QID = 'Q99999931'
OWN_IDS = (S_TMDB_ID, S_IMDB_ID, 'tt99999932', S_WIKI_ID, S_QID)
SERIES_MSG = 'Kirjasarjan linkkejä muokataan kirjasarjan sivulla.'

SERIES_TV = AdaptationData(
    kind='tv', orig_title='Sovsarjatesti', title_fi=None, year_start=2023,
    year_end=None, running=True, channels=['Apple TV+'],
    imdb_id=S_IMDB_ID, tmdb_id=S_TMDB_ID, ext_ids={'wikipedia': S_WIKI_ID})


def _clean_owned():
    p = PREFIX + '%'
    works = 'SELECT id FROM suomisf.work WHERE title LIKE :p'
    _sql(f'DELETE FROM suomisf.worklink WHERE work_id IN ({works})', p=p)
    _sql(f'DELETE FROM suomisf.worktag WHERE work_id IN ({works})', p=p)
    _sql("DELETE FROM suomisf.log WHERE table_name = 'Teos' "
         'AND object_name LIKE :p', p=p)
    _sql('DELETE FROM suomisf.work WHERE title LIKE :p', p=p)
    _sql('DELETE FROM suomisf.adaptation WHERE source_id = ANY(:ids)',
         ids=list(OWN_IDS))
    _clean()


@pytest.fixture
def owned(monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers(
        tmdb=lambda sid: SERIES_TV, wikidata=lambda qid: SERIES_TV,
        wikipedia=lambda sid: SERIES_TV))
    _clean_owned()
    yield
    _clean_owned()


def _tmdb_row(overrides=None):
    session = new_session()
    session.add(Adaptation(
        source='tmdb', source_id=S_TMDB_ID, kind='tv',
        orig_title='Sovsarjatesti', year_start=2023, running=True,
        channels=['Apple TV+'], directors=[], imdb_id=S_IMDB_ID,
        ext_ids={}, overrides=overrides or {}))
    session.commit()
    session.close()


def _work_link(work_id, link, tag=True):
    _sql('INSERT INTO suomisf.worklink (work_id, link) VALUES (:w, :u)',
         w=work_id, u=link)
    if tag:
        _sql('INSERT INTO suomisf.worktag (work_id, tag_id) '
             'VALUES (:w, :t) ON CONFLICT DO NOTHING', w=work_id, t=TV_TAG)


def _link_rows(table, column, owner_id):
    session = new_session()
    try:
        return sorted(r[0] for r in session.execute(text(
            f'SELECT link FROM suomisf.{table} WHERE {column} = :i'),
            {'i': owner_id}))
    finally:
        session.close()


def _series_links(series_id):
    return _link_rows('bookserieslink', 'bookseries_id', series_id)


def _work_links(work_id):
    return _link_rows('worklink', 'work_id', work_id)


def _series_tagged(series_id):
    session = new_session()
    try:
        return session.execute(text(
            'SELECT count(*) FROM suomisf.bookseriestag WHERE '
            'bookseries_id = :s AND tag_id = :t'),
            {'s': series_id, 't': TV_TAG}).scalar() == 1
    finally:
        session.close()


def _series_log(series_id):
    from app.orm_decl import Log
    session = new_session()
    try:
        return [r.field_name for r in session.query(Log).filter(
            Log.table_name == 'Kirjasarja', Log.table_id == series_id)]
    finally:
        session.close()


def _overrides():
    session = new_session()
    try:
        row = session.query(Adaptation).filter_by(
            source='tmdb', source_id=S_TMDB_ID).one()
        return dict(row.overrides or {})
    finally:
        session.close()


def _series_with_line():
    """ A tagged series with the TMDb link and two works (one tagged, with
    its own IMDb link of the same item; one untagged, without links). """
    _tmdb_row()
    sid = _new_series('kirjat')
    _tag_series(sid, S_TMDB)
    own, bare = _new_work(sid), _new_work(sid)
    _work_link(own, S_IMDB)
    return sid, own, bare


def _put(client, path, key, links, overrides=None):
    return client.put(path, data={'key': key, 'links': links,
                                  'overrides': overrides or {}})


def test_series_add_from_wikidata(admin_client, owned):  # noqa: F811
    sid = _new_series('lisää')
    url = f'/api/bookseries/{sid}/adaptations/wikidata'
    resp = admin_client.post(url, data={'qid': S_QID, 'save': False})
    assert resp.status_code == 200, resp.data
    assert resp.json['tag_to_add'] == 'tv-sarja'
    assert [x['url'] for x in resp.json['links_to_add']] == [
        S_WIKI, S_TMDB, S_IMDB]
    assert _series_links(sid) == [] and not _series_tagged(sid)

    resp = admin_client.post(url, data={'qid': S_QID, 'save': True})
    assert resp.status_code == 200 and resp.json['saved'] is True
    assert _series_links(sid) == sorted([S_WIKI, S_TMDB, S_IMDB])
    assert _series_tagged(sid)
    assert 'Linkit' in _series_log(sid)
    lines = admin_client.get(f'/api/bookseries/{sid}/adaptations').json
    assert [ln['key'] for ln in lines] == [f'tmdb:{S_TMDB_ID}']
    assert lines[0]['via'] is None
    # the same item again: nothing more to add
    again = admin_client.post(url, data={'qid': S_QID, 'save': False})
    assert again.json['existing'] is True
    assert again.json['links_to_add'] == [] and again.json['tag_to_add'] \
        is None


def test_series_edit_save_remove(admin_client, owned):  # noqa: F811
    sid, own, bare = _series_with_line()
    base = f'/api/bookseries/{sid}/adaptations'
    edit = admin_client.get(base + '/edit')
    assert edit.status_code == 200, edit.data
    line = edit.json[0]
    assert line['key'] == f'tmdb:{S_TMDB_ID}' and line['via'] is None
    assert line['links'] == [
        {'source': 'tmdb', 'url': S_TMDB, 'inherited': False, 'own': True}]
    resp = _put(admin_client, base, line['key'], [S_TMDB, S_IMDB],
                {'title_fi': 'Sarja!'})
    assert resp.status_code == 200, resp.data
    assert _series_links(sid) == sorted([S_TMDB, S_IMDB])
    assert _overrides() == {'title_fi': 'Sarja!'}
    assert {'Linkit', 'Sovitus'} <= set(_series_log(sid))
    # every work of the series shows the override
    assert [ln['title_fi'] for ln in _api_lines(admin_client, bare)] == [
        'Sarja!']

    resp = admin_client.post(base + '/remove', data={
        'key': line['key'], 'remove_tag': True})
    assert resp.status_code == 200 and resp.json == []
    assert _series_links(sid) == [] and not _series_tagged(sid)
    assert 'Asiasanat' in _series_log(sid)
    assert _api_lines(admin_client, bare) == []
    # the work's own IMDb link stays, a line of its own now
    assert _work_links(own) == [S_IMDB]


def test_series_stale_line_409(admin_client, owned):  # noqa: F811
    sid, _, _ = _series_with_line()
    base = f'/api/bookseries/{sid}/adaptations'
    assert _put(admin_client, base, 'tmdb:tv/1', [S_TMDB]).status_code \
        == 409
    assert admin_client.post(base + '/remove', data={
        'key': 'tmdb:tv/1'}).status_code == 409
    assert _series_links(sid) == [S_TMDB]


def test_series_routes_unknown_404(admin_client, owned):  # noqa: F811
    assert admin_client.get(
        '/api/bookseries/0/adaptations').status_code == 404
    assert admin_client.get(
        '/api/bookseries/0/adaptations/edit').status_code == 404


def test_series_edit_routes_need_admin(client, owned):
    sid = _new_series('oikeudet')
    base = f'/api/bookseries/{sid}/adaptations'
    assert client.get(base).status_code == 200
    assert client.get(base + '/edit').status_code in (401, 403, 422)
    assert _put(client, base, None, [S_TMDB]).status_code in (
        401, 403, 422)
    assert client.post(base + '/remove', data={
        'key': 'x'}).status_code in (401, 403, 422)
    assert client.post(base + '/wikidata', data={
        'qid': S_QID}).status_code in (401, 403, 422)


def test_work_edit_marks_inherited_links(admin_client, owned):  # noqa: F811
    sid, own, bare = _series_with_line()
    via = {'kind': 'bookseries', 'id': sid, 'name': f'{PREFIX} kirjat'}
    line = admin_client.get(f'/api/works/{own}/adaptations/edit').json[0]
    assert line['via'] == via
    assert line['links'] == [
        {'source': 'tmdb', 'url': S_TMDB, 'inherited': True, 'own': False},
        {'source': 'imdb', 'url': S_IMDB, 'inherited': False, 'own': True}]
    # an untagged work of the series: the line, every link inherited
    lines = admin_client.get(f'/api/works/{bare}/adaptations/edit').json
    assert [ln['via'] for ln in lines] == [via]
    assert [x['inherited'] for x in lines[0]['links']] == [True]
    # the public listing of the work page has no inherited flags
    assert 'inherited' not in _api_lines(admin_client, own)[0]['links'][0]


def test_work_remove_keeps_series_links(admin_client, owned):  # noqa: F811
    """ Review Focus 3: only the work's own links go. """
    sid, own, bare = _series_with_line()
    _sql("UPDATE suomisf.adaptation SET overrides = '{\"title_fi\": "
         "\"Sarja\"}' WHERE source_id = :s", s=S_TMDB_ID)
    key = f'tmdb:{S_TMDB_ID}'
    resp = admin_client.post(f'/api/works/{own}/adaptations/remove',
                             data={'key': key, 'remove_tag': True})
    assert resp.status_code == 200, resp.data
    assert _work_links(own) == []
    assert _series_links(sid) == [S_TMDB]
    assert _overrides() == {'title_fi': 'Sarja'}
    # still shown through the series, on both works
    assert [x['inherited'] for x in resp.json[0]['links']] == [True]
    for work_id in (own, bare):
        lines = _api_lines(admin_client, work_id)
        assert [(ln['key'], ln['title_fi']) for ln in lines] == [
            (key, 'Sarja')]
    # nothing of the work's own is left on the line
    assert admin_client.post(f'/api/works/{own}/adaptations/remove',
                             data={'key': key}).status_code == 409
    assert _series_links(sid) == [S_TMDB]


def test_work_save_refuses_inherited_link_change(
        admin_client, owned):  # noqa: F811
    sid, own, _ = _series_with_line()
    path, key = f'/api/works/{own}/adaptations', f'tmdb:{S_TMDB_ID}'
    for links in ([S_IMDB], [S_IMDB, 'https://www.themoviedb.org/tv/1']):
        resp = _put(admin_client, path, key, links)
        assert resp.status_code == 400, resp.data
        assert resp.json['msg'] == SERIES_MSG
    # the target row (TMDb) is reached only through the series
    resp = _put(admin_client, path, key, [S_TMDB, S_IMDB],
                {'title_fi': 'Ei'})
    assert resp.status_code == 400 and resp.json['msg'] == SERIES_MSG
    assert _work_links(own) == [S_IMDB] and _overrides() == {}
    # an unchanged inherited link is ignored: only the own link changes
    resp = _put(admin_client, path, key, [S_TMDB, S_OTHER_IMDB])
    assert resp.status_code == 200, resp.data
    assert _work_links(own) == [S_OTHER_IMDB]
    assert _series_links(sid) == [S_TMDB]


def test_work_count_includes_inheriting_works(
        admin_client, owned):  # noqa: F811
    """ Two works of the series, one of its sub-series and another work
    with the same TMDb link of its own. """
    sid, _, _ = _series_with_line()
    _new_work(_new_series('alasarja', parent_id=sid))
    other = _new_work(None)
    _work_link(other, S_TMDB)
    counts = [admin_client.get(path).json[0]['work_count'] for path in (
        f'/api/bookseries/{sid}/adaptations/edit',
        f'/api/works/{other}/adaptations/edit')]
    assert counts == [4, 4]


# --- Fix round 1: overrides, line lookup, new lines, Lisää sovitus -----


def _wiki_row(overrides):
    """ The series' English article of the same item (knows the TMDb id),
    with overrides typed on it. """
    session = new_session()
    session.add(Adaptation(
        source='wikipedia', source_id=S_WIKI_ID, kind='tv',
        orig_title='Sovsarjatesti', year_start=2023, running=True,
        channels=[], directors=[], tmdb_id=S_TMDB_ID, ext_ids={},
        overrides=overrides))
    session.commit()
    session.close()


def _all_overrides():
    session = new_session()
    try:
        return {r.source_id: dict(r.overrides or {}) for r in session.query(
            Adaptation).filter(Adaptation.source_id.in_(OWN_IDS))}
    finally:
        session.close()


def _work_log(work_id):
    from app.orm_decl import Log
    session = new_session()
    try:
        return [r.field_name for r in session.query(Log).filter(
            Log.table_name == 'Teos', Log.table_id == work_id)]
    finally:
        session.close()


def test_work_save_mixed_line_overrides_unchanged(
        admin_client, owned):  # noqa: F811
    """ The work owns the target (TMDb), the series the article row with
    its own override: the work can't reset or copy the overrides. """
    _tmdb_row({'year_start': 2024})
    _wiki_row({'title_fi': 'X'})
    sid = _new_series('seka')
    _tag_series(sid, S_WIKI)
    work = _new_work(sid)
    _work_link(work, S_TMDB)
    path, key = f'/api/works/{work}/adaptations', f'tmdb:{S_TMDB_ID}'
    before = _all_overrides()
    resp = _put(admin_client, path, key, [S_TMDB, S_WIKI], {})
    assert resp.status_code == 400 and resp.json['msg'] == SERIES_MSG
    assert _all_overrides() == before and _work_log(work) == []
    resp = _put(admin_client, path, key, [S_TMDB, S_IMDB, S_WIKI],
                {'year_start': 2024})
    assert resp.status_code == 200, resp.data
    assert _work_links(work) == sorted([S_TMDB, S_IMDB])
    assert _all_overrides() == before
    assert 'Sovitus' not in _work_log(work)


def test_work_save_finds_the_own_line_split_off(
        admin_client, owned):  # noqa: F811
    """ The own IMDb link changed to one of another item: the line is
    found and split off. The line had a via before the save, so its
    overrides come back unchanged and none are written (lock fix). """
    sid, own, _ = _series_with_line()
    _sql("UPDATE suomisf.adaptation SET overrides = '{\"title_fi\": "
         "\"Sarja\"}' WHERE source_id = :s", s=S_TMDB_ID)
    path, key = f'/api/works/{own}/adaptations', f'tmdb:{S_TMDB_ID}'
    resp = _put(admin_client, path, key, [S_TMDB, S_OTHER_IMDB],
                {'title_fi': 'Oma'})
    assert resp.status_code == 400 and resp.json['msg'] == SERIES_MSG
    assert _work_links(own) == [S_IMDB]
    resp = _put(admin_client, path, key, [S_TMDB, S_OTHER_IMDB],
                {'title_fi': 'Sarja'})
    assert resp.status_code == 200, resp.data
    assert _work_links(own) == [S_OTHER_IMDB]
    assert _all_overrides() == {S_TMDB_ID: {'title_fi': 'Sarja'}}
    assert sorted(ln['key'] for ln in resp.json) == [
        'imdb:tt99999932', f'tmdb:{S_TMDB_ID}']


def test_new_line_does_not_copy_series_link(
        admin_client, owned):  # noqa: F811
    sid, own, _ = _series_with_line()
    resp = _put(admin_client, f'/api/works/{own}/adaptations', None,
                [S_TMDB, S_OTHER_IMDB])
    assert resp.status_code == 200, resp.data
    assert _work_links(own) == sorted([S_IMDB, S_OTHER_IMDB])
    assert _series_links(sid) == [S_TMDB]


def test_add_from_wikidata_shown_through_series(
        admin_client, owned):  # noqa: F811
    _, _, bare = _series_with_line()
    url = f'/api/works/{bare}/adaptations/wikidata'
    resp = admin_client.post(url, data={'qid': S_QID, 'save': False})
    assert resp.status_code == 200, resp.data
    assert resp.json['existing'] is True
    assert resp.json['links_to_add'] == [] and resp.json['tag_to_add'] \
        is None
    assert admin_client.post(url, data={
        'qid': S_QID, 'save': True}).status_code == 200
    assert _work_links(bare) == []
    tags = admin_client.get(f'/api/works/{bare}').json['tags']
    assert not {t['id'] for t in tags} & set(impl.ADAPTATION_TAGS)


# --- Sovitukset listing: series items, no repeats (Task 6) -------------
# Series and works made here have PREFIX names; their genres, links, tags
# and rows are removed afterwards.

GENRE_IDS = 'SELECT id FROM suomisf.genre ORDER BY id LIMIT 2'


def _clean_listing():
    p = PREFIX + '%'
    _sql('DELETE FROM suomisf.workgenre WHERE work_id IN '
         '(SELECT id FROM suomisf.work WHERE title LIKE :p)', p=p)
    _sql('UPDATE suomisf.bookseries SET parent_id = NULL '
         'WHERE name LIKE :p', p=p)


@pytest.fixture
def listing(owned):
    _clean_listing()
    yield
    _clean_listing()


def _genres():
    session = new_session()
    try:
        return [tuple(r) for r in session.execute(text(
            'SELECT id, abbr, name FROM suomisf.genre ORDER BY id '
            'LIMIT 2'))]
    finally:
        session.close()


def _book(series_id, title, order, year, author, genre_id=None):
    wid = _new_work(series_id)
    _sql('UPDATE suomisf.work SET title = :t, bookseriesorder = :o, '
         'pubyear = :y, author_str = :a WHERE id = :w',
         t=f'{PREFIX} {title}', o=order, y=year, a=author, w=wid)
    if genre_id is not None:
        _sql('INSERT INTO suomisf.workgenre (work_id, genre_id) '
             'VALUES (:w, :g)', w=wid, g=genre_id)
    return wid


def _listing(client):
    resp = client.get('/api/adaptations')
    assert resp.status_code == 200, resp.data
    return resp.json


def _item(items, kind, item_id):
    found = [i for i in items
             if i['owner_kind'] == kind and i['id'] == item_id]
    return found[0] if found else None


def test_listing_series_item(admin_client, listing):  # noqa: F811
    (g1, a1, n1), (g2, a2, n2) = _genres()
    _tmdb_row()
    sid = _new_series('kirjat')
    _tag_series(sid, S_TMDB)
    sub = _new_series('alasarja', parent_id=sid)
    second = _book(sid, 'toinen', 2, 1990, 'Kirjoittaja, B', g1)
    first = _book(sid, 'eka', 1, 1980, 'Kirjoittaja, A', g1)
    third = _book(sub, 'kolmas', 1, 2000, 'Kirjoittaja, B', g2)
    items = _listing(admin_client)
    item = _item(items, 'bookseries', sid)
    assert set(item) == {'owner_kind', 'id', 'name', 'genres', 'authors',
                         'years', 'works', 'cover', 'lines'}
    assert item['name'] == f'{PREFIX} kirjat'
    assert item['works'] == [
        {'id': first, 'title': f'{PREFIX} eka', 'pubyear': 1980},
        {'id': second, 'title': f'{PREFIX} toinen', 'pubyear': 1990},
        {'id': third, 'title': f'{PREFIX} kolmas', 'pubyear': 2000}]
    assert item['authors'] == ['Kirjoittaja, A', 'Kirjoittaja, B']
    assert item['years'] == [1980, 1990, 2000]
    assert item['genres'] == [{'abbr': a1, 'name': n1},
                              {'abbr': a2, 'name': n2}]
    assert [ln['key'] for ln in item['lines']] == [f'tmdb:{S_TMDB_ID}']
    assert item['lines'][0]['via'] is None
    assert item['lines'][0]['links'] == [{'source': 'tmdb', 'url': S_TMDB}]
    # untagged sub-series without links of its own: no item
    assert _item(items, 'bookseries', sub) is None
    assert all(i['owner_kind'] in ('work', 'bookseries') for i in items)


def test_listing_work_row_drops_series_film(
        admin_client, inherited):  # noqa: F811
    """ Siilo (3097) has the Silo TMDb link, its series the Silo article:
    one line, shown on the series item only, with the work's TMDb link
    and the TMDb data. """
    _silo_rows()
    _sql('INSERT INTO suomisf.worklink (work_id, link) VALUES (3097, :u)',
         u=SILO_TMDB)
    _tag_series(SILO, SILO_WIKIPEDIA)
    items = _listing(admin_client)
    work = _item(items, 'work', 3097)
    assert work is None
    series = _item(items, 'bookseries', SILO)
    assert [ln['key'] for ln in series['lines']] == ['tmdb:tv/125988']
    line = series['lines'][0]
    assert line['tmdb_data'] is True and line['orig_title'] == 'Silo'
    assert line['links'] == [
        {'source': 'tmdb', 'url': SILO_TMDB},
        {'source': 'wikipedia', 'url': SILO_WIKIPEDIA}]
    assert series['lines'][0]['via'] is None
    assert 3097 in [w['id'] for w in series['works']]


def test_listing_work_own_line_stays(admin_client, listing):  # noqa: F811
    """ A work's line that joins nothing of its series stays on its row,
    with every work field and owner_kind. """
    _tmdb_row()
    sid = _new_series('oma')
    _tag_series(sid, S_TMDB)
    wid = _book(sid, 'oma', 1, 1999, 'Kirjoittaja, A')
    _work_link(wid, S_OTHER_IMDB)
    work = _item(_listing(admin_client), 'work', wid)
    assert set(work) == {'owner_kind', 'id', 'title', 'pubyear',
                         'author_str', 'genres', 'bookseries', 'cover',
                         'lines'}
    assert [ln['key'] for ln in work['lines']] == ['imdb:tt99999932']
    assert work['bookseries'] == {'id': sid, 'name': f'{PREFIX} oma'}


def test_listing_subseries_dupe_shown_in_parent_only(
        admin_client, listing):  # noqa: F811
    """ The sub-series' IMDb link is the parent's TMDb item: one line,
    on the parent with both links; the sub-series' other line stays on
    its own item. """
    _tmdb_row()
    parent = _new_series('ylä')
    child = _new_series('ala', parent_id=parent)
    _tag_series(parent, S_TMDB)
    _tag_series(child, S_IMDB)
    _sql('INSERT INTO suomisf.bookserieslink (bookseries_id, link) '
         'VALUES (:s, :u)', s=child, u=S_OTHER_IMDB)
    wid = _book(child, 'ala', 1, 2001, 'Kirjoittaja, C')
    items = _listing(admin_client)
    top = _item(items, 'bookseries', parent)
    assert [ln['key'] for ln in top['lines']] == [f'tmdb:{S_TMDB_ID}']
    assert [x['url'] for x in top['lines'][0]['links']] == [
        S_TMDB, S_IMDB]
    assert top['lines'][0]['via'] is None
    assert [w['id'] for w in top['works']] == [wid]
    sub = _item(items, 'bookseries', child)
    assert [ln['key'] for ln in sub['lines']] == ['imdb:tt99999932']
    # without the other link the sub-series has no item at all
    _sql('DELETE FROM suomisf.bookserieslink WHERE bookseries_id = :s '
         'AND link = :u', s=child, u=S_OTHER_IMDB)
    assert _item(_listing(admin_client), 'bookseries', child) is None


def test_listing_subseries_work_joins_parent_line(
        admin_client, listing):  # noqa: F811
    """ A tagged work of an untagged sub-series has the IMDb link of the
    parent's TMDb item: the parent's line carries it, the work has no
    item, an unrelated tagged work's link stays out of the series. """
    _tmdb_row()
    parent = _new_series('ylä')
    child = _new_series('ala', parent_id=parent)
    _tag_series(parent, S_TMDB)
    wid = _book(child, 'ala', 1, 2001, 'Kirjoittaja, C')
    _work_link(wid, S_IMDB)
    other = _book(child, 'muu', 2, 2002, 'Kirjoittaja, C')
    _work_link(other, S_OTHER_IMDB)
    items = _listing(admin_client)
    top = _item(items, 'bookseries', parent)
    assert [ln['key'] for ln in top['lines']] == [f'tmdb:{S_TMDB_ID}']
    assert top['lines'][0]['links'] == [
        {'source': 'tmdb', 'url': S_TMDB},
        {'source': 'imdb', 'url': S_IMDB}]
    assert top['lines'][0]['via'] is None
    assert _item(items, 'work', wid) is None
    assert [ln['key'] for ln in _item(items, 'work', other)['lines']] == [
        'imdb:tt99999932']
    assert _item(items, 'bookseries', child) is None


def test_listing_query_count_fixed(admin_client, listing):  # noqa: F811
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    def count_listing():
        calls = []
        listener = lambda *args: calls.append(1)  # noqa: E731
        event.listen(Engine, 'before_cursor_execute', listener)
        try:
            _listing(admin_client)
        finally:
            event.remove(Engine, 'before_cursor_execute', listener)
        return len(calls)
    (g1, _, _), (g2, _, _) = _genres()
    _tmdb_row()
    one = _new_series('yksi')
    _tag_series(one, S_TMDB)
    _book(one, 'a', 1, 1990, 'Kirjoittaja, A', g1)
    before = count_listing()
    two = _new_series('kaksi')
    _tag_series(two, S_IMDB)
    sub = _new_series('kaksi ala', parent_id=two)
    _tag_series(sub, S_OTHER_IMDB)
    for n, series in enumerate((two, sub, sub)):
        wid = _book(series, f'b{n}', n, 2000 + n, 'Kirjoittaja, B', g2)
        _work_link(wid, S_OTHER_IMDB)
    assert count_listing() == before


# --- Follow-up 1, item 3: a series item's cover is its first book's
# (by series order, owner 2026-12-08).


def _clean_covers():
    p = PREFIX + '%'
    editions = ('SELECT e.id FROM suomisf.edition e JOIN suomisf.work w '
                'ON w.id = e.work_id WHERE w.title LIKE :p')
    _sql('UPDATE suomisf.work SET cover_image_id = NULL '
         'WHERE title LIKE :p', p=p)
    _sql(f'DELETE FROM suomisf.editionimage WHERE edition_id IN '
         f'({editions})', p=p)
    _sql(f'DELETE FROM suomisf.edition WHERE id IN ({editions})', p=p)


@pytest.fixture
def covers(listing):
    _clean_covers()
    yield
    _clean_covers()


def _cover(work_id, year, src):
    """ An edition of the work with one cover image; its image id. """
    from app.orm_decl import Edition, EditionImage
    session = new_session()
    try:
        edition = Edition(title=f'{PREFIX} painos', pubyear=year,
                          work_id=work_id)
        session.add(edition)
        session.flush()
        image = EditionImage(edition_id=edition.id, image_src=src)
        session.add(image)
        session.commit()
        return image.id
    finally:
        session.close()


def test_listing_series_cover_is_the_first_book_with_one(
        admin_client, covers):  # noqa: F811
    """ The first book in the series that has a cover: the series' own
    books by series order (0, outside the numbering, with the unnumbered
    after it), then pubyear, then id; a sub-series' books only when none
    of its own has one. The work's chosen cover wins as on work items. """
    _tmdb_row()
    sid = _new_series('kannet')
    _tag_series(sid, S_TMDB)
    sub = _new_series('kannet ala', parent_id=sid)
    # the first book has no cover: the next one's is used, though an
    # earlier sub-series book has one
    _book(sid, 'kanneton', 1, 1970, 'Kirjoittaja, A')
    second = _book(sid, 'toinen', 2, 1990, 'Kirjoittaja, A')
    _cover(second, 1990, '/images/books/toinen.jpg')
    early = _book(sub, 'ala', 1, 1960, 'Kirjoittaja, A')
    _cover(early, 1960, '/images/books/ala.jpg')
    item = _item(_listing(admin_client), 'bookseries', sid)
    assert item['cover'] == {
        'image_src': '/images/books/toinen.jpg',
        'thumb_src': thumb_src('/images/books/toinen.jpg')}
    # number 0 is outside the numbering (an omnibus, a companion book):
    # it doesn't win though published earlier
    zero = _book(sid, 'nolla', 0, 1960, 'Kirjoittaja, A')
    _cover(zero, 1960, '/images/books/nolla.jpg')
    item = _item(_listing(admin_client), 'bookseries', sid)
    assert item['cover']['image_src'] == '/images/books/toinen.jpg'
    # order before year: number 1, published later, wins; its chosen
    # cover wins
    one = _book(sid, 'yksi', 1, 2000, 'Kirjoittaja, A')
    _cover(one, 2000, '/images/books/yksi.jpg')
    chosen = _cover(one, 2001, '/images/books/valittu.jpg')
    _sql('UPDATE suomisf.work SET cover_image_id = :c WHERE id = :w',
         c=chosen, w=one)
    item = _item(_listing(admin_client), 'bookseries', sid)
    assert item['cover']['image_src'] == '/images/books/valittu.jpg'


def test_listing_series_cover_unnumbered_series_is_the_oldest(
        admin_client, covers):  # noqa: F811
    """ A series whose books are all 0 or unnumbered: the oldest book. """
    _tmdb_row()
    sid = _new_series('numeroimaton')
    _tag_series(sid, S_TMDB)
    later = _book(sid, 'myohempi', 0, 1924, 'Kirjoittaja, A')
    _cover(later, 1924, '/images/books/myohempi.jpg')
    oldest = _book(sid, 'vanhin', None, 1889, 'Kirjoittaja, A')
    _cover(oldest, 1889, '/images/books/vanhin.jpg')
    item = _item(_listing(admin_client), 'bookseries', sid)
    assert item['cover']['image_src'] == '/images/books/vanhin.jpg'


def test_listing_series_cover_from_a_sub_series_when_none_of_its_own(
        admin_client, covers):  # noqa: F811
    _tmdb_row()
    sid = _new_series('alakannet')
    _tag_series(sid, S_TMDB)
    sub = _new_series('alakannet ala', parent_id=sid)
    _book(sid, 'kanneton', 1, 1970, 'Kirjoittaja, A')
    book = _book(sub, 'ala', 1, 1980, 'Kirjoittaja, A')
    _cover(book, 1980, '/images/books/ala.jpg')
    item = _item(_listing(admin_client), 'bookseries', sid)
    assert item['cover']['image_src'] == '/images/books/ala.jpg'


def test_listing_series_without_covers_has_none(
        admin_client, covers):  # noqa: F811
    _tmdb_row()
    sid = _new_series('kannettomat')
    _tag_series(sid, S_TMDB)
    _book(sid, 'kanneton', 1, 1970, 'Kirjoittaja, A')
    assert _item(_listing(admin_client), 'bookseries', sid)['cover'] \
        is None


# --- Part 2 final review fixes -----------------------------------------


def test_series_page_joins_work_links(
        admin_client, inherited):  # noqa: F811
    """ Siilo (3097) has the Silo TMDb link, its series the Silo
    article: the series page shows the line as the Sovitukset series
    block does, with the work's TMDb link and the TMDb data. """
    _silo_rows()
    _sql('INSERT INTO suomisf.worklink (work_id, link) VALUES (3097, :u)',
         u=SILO_TMDB)
    _tag_series(SILO, SILO_WIKIPEDIA)
    resp = admin_client.get(f'/api/bookseries/{SILO}/adaptations')
    assert resp.status_code == 200, resp.data
    assert [ln['key'] for ln in resp.json] == ['tmdb:tv/125988']
    line = resp.json[0]
    assert line['tmdb_data'] is True and line['via'] is None
    assert line['links'] == [
        {'source': 'tmdb', 'url': SILO_TMDB},
        {'source': 'wikipedia', 'url': SILO_WIKIPEDIA}]
    listed = _item(_listing(admin_client), 'bookseries', SILO)
    assert listed['lines'] == resp.json


def test_series_page_line_of_a_series_above_hidden(
        admin_client, listing):  # noqa: F811
    """ The sub-series' IMDb link is the parent's TMDb item: the line is
    the parent's (its page shows both links); the sub-series page shows
    only its other line. """
    _tmdb_row()
    parent = _new_series('ylä')
    child = _new_series('ala', parent_id=parent)
    _tag_series(parent, S_TMDB)
    _tag_series(child, S_IMDB)
    _sql('INSERT INTO suomisf.bookserieslink (bookseries_id, link) '
         'VALUES (:s, :u)', s=child, u=S_OTHER_IMDB)
    top = admin_client.get(f'/api/bookseries/{parent}/adaptations').json
    assert [ln['key'] for ln in top] == [f'tmdb:{S_TMDB_ID}']
    assert [x['url'] for x in top[0]['links']] == [S_TMDB, S_IMDB]
    sub = admin_client.get(f'/api/bookseries/{child}/adaptations').json
    assert [ln['key'] for ln in sub] == ['imdb:tt99999932']


def test_work_save_own_link_removed_mixed_line(
        admin_client, owned):  # noqa: F811
    """ The work owns the TMDb link (the target, overrides
    {title_fi: Y}), the series the article of the same item. Removing
    the work's TMDb link moves the line to the article: the echoed
    overrides are those of the line as it was. """
    _tmdb_row({'title_fi': 'Y'})
    _wiki_row({})
    sid = _new_series('poisto')
    _tag_series(sid, S_WIKI)
    work = _new_work(sid)
    _work_link(work, S_TMDB)
    resp = _put(admin_client, f'/api/works/{work}/adaptations',
                f'tmdb:{S_TMDB_ID}', [S_WIKI], {'title_fi': 'Y'})
    assert resp.status_code == 200, resp.data
    assert _work_links(work) == [] and _series_links(sid) == [S_WIKI]
    assert _all_overrides() == {S_TMDB_ID: {'title_fi': 'Y'},
                                S_WIKI_ID: {}}
    assert 'Sovitus' not in _work_log(work)


def test_work_edit_shared_link_inherited_and_own(
        admin_client, owned):  # noqa: F811
    """ A link held by both the work and its series is the series' too
    (`inherited`) and the work's (`own`); dropping it removes only the
    work's copy. """
    sid, own, _ = _series_with_line()
    _work_link(own, S_TMDB)
    base = f'/api/works/{own}/adaptations'
    line = admin_client.get(base + '/edit').json[0]
    assert line['via']['id'] == sid
    assert line['links'] == [
        {'source': 'tmdb', 'url': S_TMDB, 'inherited': True,
         'own': True},
        {'source': 'imdb', 'url': S_IMDB, 'inherited': False,
         'own': True}]
    resp = _put(admin_client, base, line['key'], [S_IMDB])
    assert resp.status_code == 200, resp.data
    assert _work_links(own) == [S_IMDB]
    assert _series_links(sid) == [S_TMDB]
    assert resp.json[0]['links'][0] == {
        'source': 'tmdb', 'url': S_TMDB, 'inherited': True, 'own': False}


def test_add_from_wikidata_says_inherited(
        admin_client, owned):  # noqa: F811
    sid, own, bare = _series_with_line()
    via = {'kind': 'bookseries', 'id': sid, 'name': f'{PREFIX} kirjat'}
    for work_id in (bare, own):
        resp = admin_client.post(
            f'/api/works/{work_id}/adaptations/wikidata',
            data={'qid': S_QID, 'save': False})
        assert resp.status_code == 200, resp.data
        assert resp.json['inherited'] is True
        assert resp.json['via'] == via
    # the series' own answer: not inherited
    resp = admin_client.post(f'/api/bookseries/{sid}/adaptations/wikidata',
                             data={'qid': S_QID, 'save': False})
    assert resp.json['existing'] is True
    assert resp.json['inherited'] is False and resp.json['via'] is None


# --- Lock fix: a line with a via keeps its overrides --------------------


def _shared_line():
    """ The series holds the article W (overrides {title_fi: X}); the
    work holds W too and its own TMDb link, the line's key (target
    overrides {year_start: 2024}). Every link of the line is the
    work's own, but the series holds W. """
    _tmdb_row({'year_start': 2024})
    _wiki_row({'title_fi': 'X'})
    sid = _new_series('jaettu')
    _tag_series(sid, S_WIKI)
    work = _new_work(sid)
    _work_link(work, S_WIKI)
    _work_link(work, S_TMDB)
    return sid, work


def test_work_save_shared_line_keeps_series_overrides(
        admin_client, owned):  # noqa: F811
    sid, work = _shared_line()
    before = _all_overrides()
    resp = _put(admin_client, f'/api/works/{work}/adaptations',
                f'tmdb:{S_TMDB_ID}', [S_TMDB, S_WIKI, S_IMDB],
                {'year_start': 2024})
    assert resp.status_code == 200, resp.data
    assert _work_links(work) == sorted([S_TMDB, S_WIKI, S_IMDB])
    assert _all_overrides() == before
    assert _all_overrides()[S_WIKI_ID] == {'title_fi': 'X'}
    assert 'Sovitus' not in _work_log(work)
    assert _series_links(sid) == [S_WIKI]


def test_work_save_shared_line_refuses_changed_overrides(
        admin_client, owned):  # noqa: F811
    _, work = _shared_line()
    before = _all_overrides()
    resp = _put(admin_client, f'/api/works/{work}/adaptations',
                f'tmdb:{S_TMDB_ID}', [S_TMDB, S_WIKI, S_IMDB],
                {'year_start': 2025})
    assert resp.status_code == 400 and resp.json['msg'] == SERIES_MSG
    assert _work_links(work) == sorted([S_TMDB, S_WIKI])
    assert _all_overrides() == before and _work_log(work) == []


def test_add_from_wikidata_shared_only_line_inherited(
        admin_client, owned):  # noqa: F811
    """ The work holds the series' TMDb link and nothing else: the film
    is shown through the series, so nothing is added. """
    sid, own, _ = _series_with_line()
    _sql('DELETE FROM suomisf.worklink WHERE work_id = :w', w=own)
    _work_link(own, S_TMDB)
    url = f'/api/works/{own}/adaptations/wikidata'
    resp = admin_client.post(url, data={'qid': S_QID, 'save': False})
    assert resp.status_code == 200, resp.data
    assert resp.json['inherited'] is True
    assert resp.json['via']['id'] == sid
    assert resp.json['links_to_add'] == [] and resp.json['tag_to_add'] \
        is None
    assert admin_client.post(url, data={
        'qid': S_QID, 'save': True}).status_code == 200
    assert _work_links(own) == [S_TMDB]


# --- Short stories: own adaptation links (Part 3) ----------------------
# Stories made here have the PREFIX title. Story 935 (Rita Hayworth ja
# Shawshankin vankila) comes from the dump without links or elokuva /
# tv-sarja tags; the links, tags and log rows given to it here are removed
# afterwards.

RITA = 935


def _clean_stories():
    p = PREFIX + '%'
    stories = 'SELECT id FROM suomisf.shortstory WHERE title LIKE :p'
    for table in ('storylink', 'storytag', 'storygenre',
                  'storycontributor'):
        _sql(f'DELETE FROM suomisf.{table} WHERE shortstory_id IN '
             f'({stories})', p=p)
    _sql("DELETE FROM suomisf.log WHERE table_name = 'Novelli' "
         'AND object_name LIKE :p', p=p)
    _sql('DELETE FROM suomisf.shortstory WHERE title LIKE :p', p=p)


@pytest.fixture
def stories(clean):
    _clean_stories()
    yield
    _clean_stories()


def _create_story(client, links, tags):
    resp = client.post('/api/shorts', data={'data': {
        'title': f'{PREFIX} novelli {len(links)}{len(tags)}',
        'type': {'id': 1}, 'contributors': [], 'genres': [],
        'links': [{'link': u, 'description': 't'} for u in links],
        'tags': tags}})
    assert resp.status_code == 201, resp.data
    return int(resp.json)


def test_tagged_story_reads_tmdb_link(
        admin_client, stories, monkeypatch):  # noqa: F811
    readers = Readers()
    monkeypatch.setattr(impl, 'default_readers', readers)
    sid = _create_story(admin_client, [TMDB], [{'id': TV_TAG}])
    assert readers.calls == [('tmdb', 'tv/99999931')]
    assert _rows()['tv/99999931'].error is None
    # a story save reads too (nothing new here)
    assert admin_client.put('/api/shorts', data={'data': {
        'id': sid, 'notes': 'x'}}).status_code == 200
    assert readers.calls == [('tmdb', 'tv/99999931')]


def test_untagged_story_reads_nothing(
        admin_client, stories, monkeypatch):  # noqa: F811
    readers = Readers()
    monkeypatch.setattr(impl, 'default_readers', readers)
    sid = _create_story(admin_client, [TMDB, WIKIPEDIA], [])
    assert readers.calls == [] and _rows() == {}
    assert admin_client.put('/api/shorts', data={'data': {
        'id': sid, 'notes': 'x'}}).status_code == 200
    assert readers.calls == []
    # Adding the tag reads the link, but never the Wikipedia article.
    assert admin_client.put(
        f'/api/story/{sid}/tags/{TV_TAG}').status_code == 200
    assert readers.calls == [('tmdb', 'tv/99999931')]


def test_job_reads_unread_story_links(stories):
    from app.orm_decl import ShortStory, StoryLink, StoryTag
    session = new_session()
    story = ShortStory(title=PREFIX + ' job', story_type=1)
    session.add(story)
    session.commit()
    session.add_all([StoryTag(shortstory_id=story.id, tag_id=TV_TAG),
                     StoryLink(shortstory_id=story.id, link=TMDB)])
    session.commit()
    assert ('tmdb', 'tv/99999931') in impl.unread_links(session)
    assert impl._parsed_links(session.get(ShortStory, story.id))


def _story_state():
    """ Story 935's adaptation tags, links and log row ids. """
    session = new_session()
    try:
        tags = {r[0] for r in session.execute(text(
            'SELECT tag_id FROM suomisf.storytag WHERE shortstory_id = :s '
            'AND tag_id = ANY(:t)'),
            {'s': RITA, 't': list(impl.ADAPTATION_TAGS)})}
        logs = {r[0] for r in session.execute(text(
            "SELECT id FROM suomisf.log WHERE table_name = 'Novelli' "
            'AND table_id = :s'), {'s': RITA})}
        return tags, logs
    finally:
        session.close()


@pytest.fixture
def rita(owned):
    tags, logs = _story_state()
    assert tags == set(), 'story 935 already has an adaptation tag'
    assert _story_links(RITA) == [], 'story 935 already has links'
    yield
    _sql('DELETE FROM suomisf.storylink WHERE shortstory_id = :s', s=RITA)
    _sql('DELETE FROM suomisf.storytag WHERE shortstory_id = :s '
         'AND tag_id = ANY(:t)', s=RITA, t=list(impl.ADAPTATION_TAGS))
    _sql("DELETE FROM suomisf.log WHERE table_name = 'Novelli' "
         'AND table_id = :s AND NOT id = ANY(:keep)', s=RITA,
         keep=list(logs))


def _story_links(story_id):
    return _link_rows('storylink', 'shortstory_id', story_id)


def _story_log(story_id):
    from app.orm_decl import Log
    session = new_session()
    try:
        return [r.field_name for r in session.query(Log).filter(
            Log.table_name == 'Novelli', Log.table_id == story_id)]
    finally:
        session.close()


def test_story_add_edit_save_remove(admin_client, rita):  # noqa: F811
    base = f'/api/shorts/{RITA}/adaptations'
    assert admin_client.get(base).json == []
    resp = admin_client.post(base + '/wikidata',
                             data={'qid': S_QID, 'save': False})
    assert resp.status_code == 200, resp.data
    assert resp.json['tag_to_add'] == 'tv-sarja'
    assert _story_links(RITA) == []

    # Lisää sovitus adds the links and the tag to the story
    resp = admin_client.post(base + '/wikidata',
                             data={'qid': S_QID, 'save': True})
    assert resp.status_code == 200 and resp.json['saved'] is True
    assert _story_links(RITA) == sorted([S_WIKI, S_TMDB, S_IMDB])
    assert _story_state()[0] == {TV_TAG}
    assert 'Linkit' in _story_log(RITA)
    lines = admin_client.get(base).json
    assert [ln['key'] for ln in lines] == [f'tmdb:{S_TMDB_ID}']
    assert lines[0]['via'] is None
    links = admin_client.get(f'/api/shorts/{RITA}').json['links']
    assert sorted(x['link'] for x in links) == sorted(
        [S_WIKI, S_TMDB, S_IMDB])

    edit = admin_client.get(base + '/edit')
    assert edit.status_code == 200, edit.data
    line = edit.json[0]
    assert all(x['own'] and not x['inherited'] for x in line['links'])
    resp = _put(admin_client, base, line['key'], [S_TMDB],
                {'title_fi': 'Novellisarja!'})
    assert resp.status_code == 200, resp.data
    assert _story_links(RITA) == [S_TMDB]
    assert _overrides() == {'title_fi': 'Novellisarja!'}
    assert 'Sovitus' in _story_log(RITA)
    assert _put(admin_client, base, 'tmdb:tv/1', [S_TMDB]).status_code \
        == 409

    resp = admin_client.post(base + '/remove', data={
        'key': line['key'], 'remove_tag': True})
    assert resp.status_code == 200 and resp.json == []
    assert _story_links(RITA) == [] and _story_state()[0] == set()
    assert 'Asiasanat' in _story_log(RITA)


def test_story_routes_unknown_404(admin_client, owned):  # noqa: F811
    for path in ('/api/shorts/0/adaptations',
                 '/api/shorts/0/adaptations/edit'):
        assert admin_client.get(path).status_code == 404
    assert _put(admin_client, '/api/shorts/0/adaptations', None,
                [S_TMDB]).status_code == 404
    assert admin_client.post('/api/shorts/0/adaptations/remove', data={
        'key': 'x'}).status_code == 404
    assert admin_client.post('/api/shorts/0/adaptations/wikidata', data={
        'qid': S_QID}).status_code == 404


def test_story_edit_routes_need_admin(client, rita):
    base = f'/api/shorts/{RITA}/adaptations'
    assert client.get(base).status_code == 200
    assert client.get(base + '/edit').status_code in (401, 403, 422)
    assert _put(client, base, None, [S_TMDB]).status_code in (
        401, 403, 422)
    assert client.post(base + '/remove', data={
        'key': 'x'}).status_code in (401, 403, 422)
    assert client.post(base + '/wikidata', data={
        'qid': S_QID}).status_code in (401, 403, 422)


# --- Short stories: collections show story lines (Task 9) --------------
# Collections made here are PREFIX works with one edition each; their
# editions and editionshortstory rows are removed afterwards. Rows put
# into dump tables (story 935's links and tag, a story of a dump
# edition) belong to the test's own story or are removed by `rita`.

KAUHUN_VUODENAJAT = 3658
RITA_TITLE = 'Rita Hayworth ja Shawshankin vankila'
STORY_MSG = 'Novellin linkkejä muokataan novellin sivulla.'


def _clean_collections():
    p = PREFIX + '%'
    editions = ('SELECT e.id FROM suomisf.edition e JOIN suomisf.work w '
                'ON w.id = e.work_id WHERE w.title LIKE :p')
    _sql('DELETE FROM suomisf.editionshortstory WHERE edition_id IN '
         f'({editions}) OR shortstory_id IN (SELECT id FROM '
         'suomisf.shortstory WHERE title LIKE :p)', p=p)
    _sql(f'DELETE FROM suomisf.edition WHERE id IN ({editions})', p=p)
    # the series go before the works (the `clean` fixture)
    _sql('UPDATE suomisf.work SET bookseries_id = NULL '
         'WHERE title LIKE :p', p=p)


@pytest.fixture
def collections(rita, stories):
    _clean_collections()
    yield
    _clean_collections()


def _story_link(story_id, link, tag=True):
    _sql('INSERT INTO suomisf.storylink (shortstory_id, link) '
         'VALUES (:s, :u)', s=story_id, u=link)
    if tag:
        _sql('INSERT INTO suomisf.storytag (shortstory_id, tag_id) '
             'VALUES (:s, :t) ON CONFLICT DO NOTHING', s=story_id,
             t=TV_TAG)


def _new_story(title, year=None):
    from app.orm_decl import ShortStory
    session = new_session()
    story = ShortStory(title=f'{PREFIX} {title}', story_type=1,
                       pubyear=year)
    session.add(story)
    session.commit()
    sid = story.id
    session.close()
    return sid


def _collection(title, year, story_ids, series_id=None):
    """ A work with one edition holding the stories. """
    from app.orm_decl import Edition, EditionShortStory, Work
    session = new_session()
    work = Work(title=f'{PREFIX} {title}', pubyear=year,
                bookseries_id=series_id)
    session.add(work)
    session.flush()
    edition = Edition(title=work.title, pubyear=year, work_id=work.id)
    session.add(edition)
    session.flush()
    session.add_all([EditionShortStory(edition_id=edition.id,
                                       shortstory_id=s, order_num=n)
                     for n, s in enumerate(story_ids)])
    session.commit()
    wid = work.id
    session.close()
    return wid


def _rita_via():
    return {'kind': 'story', 'id': RITA, 'name': RITA_TITLE}


def test_collection_shows_story_adaptation(
        admin_client, collections):  # noqa: F811
    # the collection (tagged elokuva in the dump) has no lines of its own
    assert _api_lines(admin_client, KAUHUN_VUODENAJAT) == []
    _tmdb_row()
    _story_link(RITA, S_TMDB, tag=False)
    # an untagged story gives nothing
    assert _api_lines(admin_client, KAUHUN_VUODENAJAT) == []
    _story_link(RITA, S_IMDB)
    lines = _api_lines(admin_client, KAUHUN_VUODENAJAT)
    assert [ln['key'] for ln in lines] == [f'tmdb:{S_TMDB_ID}']
    assert lines[0]['via'] == _rita_via()
    assert lines[0]['links'] == [{'source': 'tmdb', 'url': S_TMDB},
                                 {'source': 'imdb', 'url': S_IMDB}]
    assert lines[0]['orig_title'] == 'Sovsarjatesti'
    # the editor marks the story's links inherited
    edit = admin_client.get(
        f'/api/works/{KAUHUN_VUODENAJAT}/adaptations/edit').json
    assert edit[0]['via'] == _rita_via()
    assert [(x['inherited'], x['own']) for x in edit[0]['links']] == [
        (True, False), (True, False)]


def test_collection_with_two_adapted_stories(
        admin_client, collections):  # noqa: F811
    _tmdb_row()
    other = _new_story('toinen')
    _story_link(RITA, S_TMDB)
    _story_link(other, S_OTHER_IMDB)
    wid = _collection('kokoelma', 1990, [RITA, other])
    lines = _api_lines(admin_client, wid)
    assert [(ln['key'], ln['via']) for ln in lines] == [
        (f'tmdb:{S_TMDB_ID}', _rita_via()),
        ('imdb:tt99999932',
         {'kind': 'story', 'id': other, 'name': f'{PREFIX} toinen'})]


def test_story_in_two_collections(
        admin_client, collections):  # noqa: F811
    _tmdb_row()
    _story_link(RITA, S_TMDB)
    wid = _collection('kokoelma', 1990, [RITA])
    for work_id in (KAUHUN_VUODENAJAT, wid):
        lines = _api_lines(admin_client, work_id)
        assert [(ln['key'], ln['via']) for ln in lines] == [
            (f'tmdb:{S_TMDB_ID}', _rita_via())]
    # the card counts the collections that show it
    edit = admin_client.get(f'/api/shorts/{RITA}/adaptations/edit').json
    assert edit[0]['work_count'] == 2
    edit = admin_client.get(f'/api/works/{wid}/adaptations/edit').json
    assert edit[0]['work_count'] == 2


def test_untag_story_clears_collections(
        admin_client, collections):  # noqa: F811
    """ Review Focus 4: derived, so the tag's removal empties every
    collection at once. """
    _tmdb_row()
    _story_link(RITA, S_TMDB)
    wid = _collection('kokoelma', 1990, [RITA])
    assert _api_lines(admin_client, wid) != []
    assert _item(_listing(admin_client), 'story', RITA) is not None
    resp = admin_client.delete(f'/api/story/{RITA}/tags/{TV_TAG}')
    assert resp.status_code == 200, resp.data
    for work_id in (KAUHUN_VUODENAJAT, wid):
        assert _api_lines(admin_client, work_id) == []
    assert _item(_listing(admin_client), 'story', RITA) is None
    assert _story_links(RITA) == [S_TMDB]


def _person():
    session = new_session()
    try:
        return tuple(session.execute(text(
            'SELECT id, name FROM suomisf.person ORDER BY id LIMIT 1'
        )).one())
    finally:
        session.close()


def test_listing_story_item_and_collection_without_dupe(
        admin_client, collections):  # noqa: F811
    """ The story's line is on the story item, with the collection's
    own IMDb link of the same item; the collection keeps its other
    line. An untagged collection has no item. """
    (g1, a1, n1), _ = _genres()
    person_id, person = _person()
    _tmdb_row()
    story = _new_story('novelli', 1985)
    _sql('INSERT INTO suomisf.storycontributor (shortstory_id, '
         'person_id, role_id) VALUES (:s, :p, 1)', s=story, p=person_id)
    _sql('INSERT INTO suomisf.storygenre (shortstory_id, genre_id) '
         'VALUES (:s, :g)', s=story, g=g1)
    _story_link(story, S_TMDB)
    later = _collection('myöhempi', 2001, [story])
    first = _collection('kokoelma', 1990, [story])
    _work_link(first, S_IMDB)
    _work_link(first, S_OTHER_IMDB)
    items = _listing(admin_client)
    item = _item(items, 'story', story)
    assert item == {
        'owner_kind': 'story', 'id': story,
        'title': f'{PREFIX} novelli', 'pubyear': 1985,
        'authors': [person], 'author_str': person,
        'genres': [{'abbr': a1, 'name': n1}],
        'collections': [
            {'id': first, 'title': f'{PREFIX} kokoelma', 'pubyear': 1990},
            {'id': later, 'title': f'{PREFIX} myöhempi', 'pubyear': 2001}],
        'lines': item['lines']}
    assert [ln['key'] for ln in item['lines']] == [f'tmdb:{S_TMDB_ID}']
    assert item['lines'][0]['via'] is None
    assert item['lines'][0]['links'] == [
        {'source': 'tmdb', 'url': S_TMDB},
        {'source': 'imdb', 'url': S_IMDB}]
    work = _item(items, 'work', first)
    assert [ln['key'] for ln in work['lines']] == ['imdb:tt99999932']
    assert _item(items, 'work', later) is None


def test_listing_series_wins_over_story(
        admin_client, collections, listing):  # noqa: F811
    """ A collection's line holding a series link and a story link: via
    the series on the work page; on the Sovitukset page the series item
    shows it (with the story's link), the story has no item. """
    _tmdb_row()
    sid = _new_series('sarja')
    _tag_series(sid, S_TMDB)
    story = _new_story('novelli')
    _story_link(story, S_IMDB)
    wid = _collection('kokoelma', 1990, [story], series_id=sid)
    lines = _api_lines(admin_client, wid)
    assert [ln['via']['kind'] for ln in lines] == ['bookseries']
    items = _listing(admin_client)
    series = _item(items, 'bookseries', sid)
    assert [x['url'] for x in series['lines'][0]['links']] == [
        S_TMDB, S_IMDB]
    assert _item(items, 'story', story) is None
    page = admin_client.get(f'/api/bookseries/{sid}/adaptations').json
    assert page == series['lines']


def test_work_save_refuses_story_link_change(
        admin_client, collections):  # noqa: F811
    _tmdb_row()
    _story_link(RITA, S_TMDB)
    wid = _collection('kokoelma', 1990, [RITA])
    _work_link(wid, S_IMDB)
    path, key = f'/api/works/{wid}/adaptations', f'tmdb:{S_TMDB_ID}'
    resp = _put(admin_client, path, key, [S_IMDB])
    assert resp.status_code == 400 and resp.json['msg'] == STORY_MSG
    resp = _put(admin_client, path, key, [S_TMDB, S_IMDB],
                {'title_fi': 'Ei'})
    assert resp.status_code == 400 and resp.json['msg'] == STORY_MSG
    assert _work_links(wid) == [S_IMDB] and _overrides() == {}
    # an unchanged story link is ignored: only the own link changes
    resp = _put(admin_client, path, key, [S_TMDB, S_OTHER_IMDB])
    assert resp.status_code == 200, resp.data
    assert _work_links(wid) == [S_OTHER_IMDB]
    assert _story_links(RITA) == [S_TMDB]


def test_listing_query_count_fixed_with_stories(
        admin_client, collections):  # noqa: F811
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    def count_listing():
        calls = []
        listener = lambda *args: calls.append(1)  # noqa: E731
        event.listen(Engine, 'before_cursor_execute', listener)
        try:
            items = _listing(admin_client)
        finally:
            event.remove(Engine, 'before_cursor_execute', listener)
        return len(calls), items
    (g1, _, _), (g2, _, _) = _genres()
    person_id, _ = _person()
    _tmdb_row()
    one = _new_story('yksi')
    _story_link(one, S_TMDB)
    _collection('a', 1990, [one])
    before, _ = count_listing()
    for n in range(3):
        story = _new_story(f'n{n}', 2000 + n)
        _sql('INSERT INTO suomisf.storycontributor (shortstory_id, '
             'person_id, role_id) VALUES (:s, :p, 1)', s=story,
             p=person_id)
        _sql('INSERT INTO suomisf.storygenre (shortstory_id, genre_id) '
             'VALUES (:s, :g)', s=story, g=(g1, g2)[n % 2])
        _story_link(story, S_OTHER_IMDB)
        wid = _collection(f'b{n}', 2000 + n, [one, story])
        _work_link(wid, S_IMDB)
    after, items = count_listing()
    assert after == before
    assert sum(i['owner_kind'] == 'story' for i in items) >= 4


def test_story_page_lines_are_its_listing_lines(
        admin_client, collections, listing):  # noqa: F811
    """ The story page shows the story's listing item lines: a
    collection's own IMDb link joins the story's line, and a line
    joined with a collection's series line is left to the series. """
    _tmdb_row()
    sid = _new_series('sarja')
    _tag_series(sid, S_OTHER_IMDB)
    story = _new_story('novelli', 1985)
    page = f'/api/shorts/{story}/adaptations'
    _story_link(story, S_TMDB, tag=False)
    # an untagged story has no lines
    assert admin_client.get(page).json == []
    _story_link(story, S_OTHER_IMDB)
    wid = _collection('kokoelma', 1990, [story], series_id=sid)
    _work_link(wid, S_IMDB)
    item = _item(_listing(admin_client), 'story', story)
    assert [ln['key'] for ln in item['lines']] == [f'tmdb:{S_TMDB_ID}']
    assert [x['url'] for x in item['lines'][0]['links']] == [
        S_TMDB, S_IMDB]
    assert admin_client.get(page).json == item['lines']


def test_listing_story_author_str_as_works(
        admin_client, collections):  # noqa: F811
    """ A story's authors group as a work's: author_str is the names
    joined with ' & ', as Work.author_str. """
    session = new_session()
    try:
        people = session.execute(text(
            'SELECT id, name FROM suomisf.person ORDER BY alt_name, id '
            'LIMIT 2')).all()
    finally:
        session.close()
    _tmdb_row()
    story = _new_story('kaksi', 1985)
    for person_id, _ in people:
        _sql('INSERT INTO suomisf.storycontributor (shortstory_id, '
             'person_id, role_id) VALUES (:s, :p, 1)', s=story,
             p=person_id)
    _story_link(story, S_TMDB)
    _collection('kokoelma', 1990, [story])
    item = _item(_listing(admin_client), 'story', story)
    assert item['authors'] == [n for _, n in people]
    assert item['author_str'] == ' & '.join(n for _, n in people)


# --- Lisää sovitus suggests the films of a book item (followup-1 item 1).
# Wikidata answers are the trimmed captures in tests/fixtures/adaptations
# (the novella Q968314 and its derivative work Q172241), served by a
# stand-in get through the real readers; a 400 saves nothing.

BOOK_QID = 'Q968314'
BOOK_MSG = ('Rita Hayworth ja Shawshankin vankila (Q968314) ei ole '
            'elokuva eikä sarja.')
SHAWSHANK = {'qid': 'Q172241', 'label': 'Rita Hayworth – avain pakoon',
             'year': 1994, 'kind': 'elokuva'}
SUGGEST_OWNERS = ['/api/works/1', '/api/bookseries/620',
                  f'/api/shorts/{RITA}']


def _fixture(name):
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                        'fixtures', 'adaptations', name)
    with open(path, encoding='utf-8') as f:
        return json.load(f)


class _Answer:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data

    def raise_for_status(self):
        pass


def _wikidata_get(url, params=None, headers=None, timeout=None):
    """ The captured book item and its derivative works' batched read;
    the Wikipedia article of the novella names the book item. """
    if 'wikipedia.org' in url:
        return _Answer({'query': {'pages': [
            {'pageprops': {'wikibase_item': BOOK_QID}}]}})
    if 'Special:EntityData' in url:
        return _Answer(_fixture(f'wikidata_{BOOK_QID}.json'))
    return _Answer(_fixture(f'wikidata_derived_{BOOK_QID}.json'))


@pytest.fixture
def book_item(monkeypatch):
    def wikidata(qid):
        return read_wikidata(qid, get=_wikidata_get)

    def wikipedia(sid):
        return read_wikipedia(sid, get=_wikidata_get)
    monkeypatch.setattr(impl, 'default_readers', Readers(
        wikidata=wikidata, wikipedia=wikipedia))
    monkeypatch.setattr(impl, 'read_derived',
                        lambda ids: read_derived(ids, get=_wikidata_get))


def _owner_links(client, owner):
    return client.get(owner).json['links']


@pytest.mark.parametrize('owner', SUGGEST_OWNERS)
@pytest.mark.parametrize('given', [
    BOOK_QID, 'https://fi.wikipedia.org/wiki/Rita_Hayworth_ja_Shawshankin_'
    'vankila'])
def test_add_book_item_suggests_its_films(
        admin_client, book_item, owner, given):  # noqa: F811
    before = _owner_links(admin_client, owner)
    resp = admin_client.post(owner + '/adaptations/wikidata',
                             data={'qid': given, 'save': True})
    assert resp.status_code == 400, resp.data
    assert resp.json == {'msg': BOOK_MSG[:-1] + '. Siihen perustuvat:',
                         'suggestions': [SHAWSHANK]}
    assert _owner_links(admin_client, owner) == before


def test_add_book_item_suggestions_unread_keeps_the_refusal(
        admin_client, book_item, monkeypatch):  # noqa: F811
    def down(ids):
        raise AdaptationReadError('timeout')
    monkeypatch.setattr(impl, 'read_derived', down)
    resp = admin_client.post(f'/api/shorts/{RITA}/adaptations/wikidata',
                             data={'qid': BOOK_QID})
    assert resp.status_code == 400
    assert resp.json == {'msg': BOOK_MSG, 'suggestions': []}


def test_add_book_item_without_films_says_so(
        admin_client, monkeypatch):  # noqa: F811
    def book(qid):
        raise NotAnAdaptation('ei elokuva eikä sarja: Q190192',
                              qid='Q190192', label='Dyyni')
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=book))
    monkeypatch.setattr(impl, 'read_derived',
                        lambda ids: pytest.fail('nothing to read'))
    resp = admin_client.post('/api/works/1/adaptations/wikidata',
                             data={'qid': 'Q190192'})
    assert resp.status_code == 400
    assert resp.json == {
        'msg': 'Dyyni (Q190192) ei ole elokuva eikä sarja.',
        'suggestions': []}


def test_add_unknown_label_keeps_todays_text(
        admin_client, monkeypatch):  # noqa: F811
    """ A Wikipedia page without an item: no label, today's text. """
    def missing(sid):
        raise NotAnAdaptation('ei elokuva eikä sarja: Wikipedia-sivua '
                              'fi:X ei löydy Wikidatasta')
    monkeypatch.setattr(impl, 'default_readers', Readers(wikipedia=missing))
    resp = admin_client.post('/api/works/1/adaptations/wikidata',
                             data={'qid': 'https://fi.wikipedia.org/wiki/X'})
    assert resp.status_code == 400
    assert resp.json == {'msg': 'ei elokuva eikä sarja: Wikipedia-sivua '
                                'fi:X ei löydy Wikidatasta',
                         'suggestions': []}
