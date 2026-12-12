"""
Sovitukset: reading adaptation details when a save makes a work tagged and
linked, and GET /api/adaptations and /api/works/<id>/adaptations
(suomisf-ui docs/ui-redesign/pages/sovitukset.md, plan
docs/ui-redesign/implementation/2026-12-05-sovitukset.md).

The readers are stand-ins (no network); the links and adaptation rows these
tests create are removed afterwards. Works 2949 (Dyyni, ensimmäinen osa,
series 620) and 3272 (Teemestarin kirja) are tagged elokuva in the dump.
"""

import datetime

import pytest

import app.impl_adaptations as impl
from app.adaptation_sources import (AdaptationData, AdaptationReadError,
                                    NotAnAdaptation)
from app.orm_decl import Adaptation, Tag
from app.route_helpers import new_session

DUNE_TMDB = 'https://www.themoviedb.org/movie/841-dune'
DUNE_IMDB = 'https://www.imdb.com/title/tt0087182/'
DUNE_WIKIDATA = 'https://www.wikidata.org/wiki/Q114819'
NOVEL_WIKIDATA = 'https://www.wikidata.org/wiki/Q190192'
DUNE_WIKIPEDIA_ID = 'fi:Dyyni_(vuoden_1984_elokuva)'
DUNE_WIKIPEDIA = 'https://fi.wikipedia.org/wiki/Dyyni_(vuoden_1984_elokuva)'
NOVEL_WIKIPEDIA = 'https://fi.wikipedia.org/wiki/Dyyni_(romaani)'
TEST_SOURCE_IDS = ('movie/841', 'Q114819', 'Q190192', DUNE_WIKIPEDIA_ID, 'fi:Dyyni_(romaani)',
                   'en:Dune_(1984_film)', 'tt0087182', 'tt1234567', 'Q135968437')
ELONET = 'https://elonet.finna.fi/Record/kavi.elonet_elokuva_115493'
ARCHIVE = 'https://archive.org/details/lost_world'


@pytest.fixture
def admin_client(api_client):
    """ An API client logged in as the test admin. """
    api_client.login('Test Admin', 'testadminpass123')
    return api_client

DUNE = AdaptationData(kind='film', orig_title='Dune', title_fi='Dyyni', year_start=1984,
                      year_end=None, running=False, directors=['David Lynch'], channels=[],
                      imdb_id='tt0087182')


class Readers:
    """ Stand-in readers that count their calls. """

    def __init__(self, tmdb=None, wikidata=None, wikipedia=None):
        self.calls = []
        self._tmdb = tmdb or (lambda sid: DUNE)
        self._wikidata = wikidata or (lambda qid: DUNE)
        self._wikipedia = wikipedia or (lambda sid: DUNE)

    def __call__(self):
        def tmdb(sid):
            self.calls.append(('tmdb', sid))
            return self._tmdb(sid)

        def wikidata(qid):
            self.calls.append(('wikidata', qid))
            return self._wikidata(qid)

        def wikipedia(sid):
            self.calls.append(('wikipedia', sid))
            return self._wikipedia(sid)
        return {'tmdb': tmdb, 'wikidata': wikidata, 'wikipedia': wikipedia}


def _rows():
    session = new_session()
    return {r.source_id: r for r in session.query(Adaptation).filter(
        Adaptation.source_id.in_(TEST_SOURCE_IDS)).all()}


def _clean_rows():
    session = new_session()
    session.query(Adaptation).filter(Adaptation.source_id.in_(TEST_SOURCE_IDS)).delete(
        synchronize_session=False)
    session.commit()


def _set_links(client, work_id, links):
    work = client.get(f'/api/works/{work_id}').json
    work['links'] = [{'link': url, 'description': 'test'} for url in links]
    resp = client.put('/api/works', data={'data': work})
    assert resp.status_code == 200, resp.get_data(as_text=True)


@pytest.fixture
def restore(admin_client):
    """ Puts the touched works' links and tags back and removes the rows. """
    saved = {w: admin_client.get(f'/api/works/{w}').json for w in (2949, 3272)}
    _clean_rows()
    yield
    for work_id, work in saved.items():
        admin_client.put('/api/works', data={'data': work})
        if any(t['id'] == 401 for t in work['tags']):
            admin_client.put(f'/api/work/{work_id}/tags/401')
    _clean_rows()


def test_save_with_tmdb_link_on_tagged_work_reads_it(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])
    row = _rows()['movie/841']
    assert (row.source, row.orig_title, row.title_fi, row.error) == ('tmdb', 'Dune', 'Dyyni', None)
    assert row.fetched_at is not None


def test_tag_added_to_linked_work_reads_it(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    assert admin_client.delete('/api/work/3272/tags/401').status_code == 200
    _set_links(admin_client, 3272, [DUNE_TMDB])
    assert 'movie/841' not in _rows()
    assert admin_client.put('/api/work/3272/tags/401').status_code == 200
    assert 'movie/841' in _rows()


def test_untagged_work_reads_nothing(admin_client, restore, monkeypatch):
    readers = Readers()
    monkeypatch.setattr(impl, 'default_readers', readers)
    assert admin_client.delete('/api/work/3272/tags/401').status_code == 200
    _set_links(admin_client, 3272, [DUNE_TMDB])
    assert readers.calls == [] and _rows() == {}


def test_already_read_not_read_again(admin_client, restore, monkeypatch):
    readers = Readers()
    monkeypatch.setattr(impl, 'default_readers', readers)
    _set_links(admin_client, 2949, [DUNE_TMDB])
    _set_links(admin_client, 2949, [DUNE_TMDB, DUNE_IMDB])
    assert readers.calls == [('tmdb', 'movie/841')]


def test_tmdb_down_still_saves(admin_client, restore, monkeypatch):
    def down(sid):
        raise AdaptationReadError('timeout')
    monkeypatch.setattr(impl, 'default_readers', Readers(tmdb=down))
    _set_links(admin_client, 2949, [DUNE_TMDB])
    assert [l['link'] for l in admin_client.get('/api/works/2949').json['links']] == [DUNE_TMDB]
    assert _rows()['movie/841'].error == 'timeout'
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert len(lines) == 1
    assert lines[0]['read'] is False and lines[0]['key'] == 'tmdb:movie/841'
    # the source's own address, without the slug
    assert lines[0]['links'] == [{'source': 'tmdb', 'url': 'https://www.themoviedb.org/movie/841'}]


def test_imdb_link_joins_matching_line(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB, DUNE_IMDB])
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert len(lines) == 1
    line = lines[0]
    assert [l['source'] for l in line['links']] == ['tmdb', 'imdb']
    assert (line['kind'], line['title_fi'], line['orig_title'], line['year_start']) == ('film', 'Dyyni', 'Dune', 1984)
    assert line['directors'] == ['David Lynch'] and line['read'] is True and line['tmdb_data'] is True


def test_wikidata_joins_tmdb_line_and_gives_finnish_title(admin_client, restore, monkeypatch):
    no_fi = AdaptationData(**{**DUNE.__dict__, 'title_fi': None})
    monkeypatch.setattr(impl, 'default_readers', Readers(tmdb=lambda sid: no_fi))
    _set_links(admin_client, 2949, [DUNE_TMDB, DUNE_WIKIDATA])
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert len(lines) == 1
    assert [l['source'] for l in lines[0]['links']] == ['tmdb', 'wikidata']
    assert lines[0]['title_fi'] == 'Dyyni' and lines[0]['tmdb_data'] is True


def test_imdb_only_line(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_IMDB])
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert len(lines) == 1
    assert lines[0]['key'] == 'imdb:tt0087182'
    assert lines[0]['kind'] is None and lines[0]['read'] is False and lines[0]['tmdb_data'] is False


def test_wikidata_book_item_not_shown(admin_client, restore, monkeypatch):
    def book(qid):
        raise NotAnAdaptation('ei elokuva eikä sarja: Q190192')
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=book))
    _set_links(admin_client, 2949, [NOVEL_WIKIDATA])
    assert _rows()['Q190192'].error.startswith('ei elokuva eikä sarja')
    assert admin_client.get('/api/works/2949/adaptations').json == []


def test_tag_removed_leaves_listing(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])
    assert any(w['id'] == 2949 for w in admin_client.get('/api/adaptations').json)
    assert admin_client.delete('/api/work/2949/tags/401').status_code == 200
    assert not any(w['id'] == 2949 for w in admin_client.get('/api/adaptations').json)


def test_listing_shape(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])
    entry = next(w for w in admin_client.get('/api/adaptations').json
                 if w['owner_kind'] == 'work' and w['id'] == 2949)
    assert set(entry) == {'owner_kind', 'id', 'title', 'pubyear',
                          'author_str', 'genres', 'bookseries', 'cover',
                          'lines'}
    assert entry['bookseries'] == {'id': 620, 'name': 'Dyyni'}
    assert entry['author_str'] == 'Herbert, Frank'
    assert entry['lines'][0]['key'] == 'tmdb:movie/841'
    assert set(entry['lines'][0]) == {'key', 'kind', 'title_fi', 'orig_title', 'series', 'year_start', 'year_end',
                                      'running', 'directors', 'channels', 'links', 'read', 'tmdb_data',
                                      'overridden', 'target', 'via'}
    assert entry['lines'][0]['via'] is None


def test_link_without_scheme_gets_full_address(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, ['themoviedb.org/movie/841-dune/'])
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert lines[0]['links'] == [{'source': 'tmdb', 'url': 'https://www.themoviedb.org/movie/841'}]


def test_address_variants_of_one_item_are_one_link(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, ['https://www.themoviedb.org/movie/841',
                                    'https://www.themoviedb.org/movie/841-dune?language=fi'])
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert len(lines) == 1 and len(lines[0]['links']) == 1


def test_failed_reread_keeps_the_details_shown(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])

    def down(sid):
        raise AdaptationReadError('timeout')
    impl.read_source_item(new_session(), 'tmdb', 'movie/841', {'tmdb': down, 'wikidata': down})
    assert _rows()['movie/841'].error == 'timeout'
    line = admin_client.get('/api/works/2949/adaptations').json[0]
    assert line['read'] is True and line['orig_title'] == 'Dune' and line['year_start'] == 1984


def test_wikidata_joins_unread_tmdb_line_by_tmdb_id(admin_client, restore, monkeypatch):
    def down(sid):
        raise AdaptationReadError('timeout')
    with_tmdb = AdaptationData(**{**DUNE.__dict__, 'tmdb_id': 'movie/841'})
    monkeypatch.setattr(impl, 'default_readers', Readers(tmdb=down, wikidata=lambda qid: with_tmdb))
    _set_links(admin_client, 2949, [DUNE_TMDB, DUNE_WIKIDATA])
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert len(lines) == 1
    assert [l['source'] for l in lines[0]['links']] == ['tmdb', 'wikidata']
    assert lines[0]['read'] is True and lines[0]['year_start'] == 1984 and lines[0]['tmdb_data'] is False


def test_link_removed_leaves_listing(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])
    assert any(w['id'] == 2949 for w in admin_client.get('/api/adaptations').json)
    _set_links(admin_client, 2949, [])
    assert not any(w['id'] == 2949 for w in admin_client.get('/api/adaptations').json)


def test_listing_queries_do_not_grow_with_works(admin_client, restore, monkeypatch):
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    monkeypatch.setattr(impl, 'default_readers', Readers())

    def count_listing():
        calls = []
        listener = lambda *args: calls.append(1)
        event.listen(Engine, 'before_cursor_execute', listener)
        try:
            assert admin_client.get('/api/adaptations').status_code == 200
        finally:
            event.remove(Engine, 'before_cursor_execute', listener)
        return len(calls)
    _set_links(admin_client, 2949, [DUNE_TMDB])
    one = count_listing()
    _set_links(admin_client, 3272, [DUNE_TMDB, DUNE_IMDB])
    assert count_listing() == one


def test_elonet_and_archive_links_join_the_wikidata_line(admin_client, restore, monkeypatch):
    with_ext = AdaptationData(**{**DUNE.__dict__, 'ext_ids': {'elonet': '115493', 'archive': 'lost_world'}})
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: with_ext))
    _set_links(admin_client, 2949, [ARCHIVE, ELONET, DUNE_WIKIDATA])
    assert {k: v for k, v in _rows()['Q114819'].ext_ids.items() if not k.startswith('_')} == \
        {'elonet': '115493', 'archive': 'lost_world'}
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert len(lines) == 1
    assert [l['source'] for l in lines[0]['links']] == ['wikidata', 'elonet', 'archive']


def test_unmatched_elonet_link_is_its_own_line(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [ELONET])
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert [(l['key'], l['read'], l['kind']) for l in lines] == [('elonet:115493', False, None)]


# --- Lisää sovitus: POST /api/works/<id>/adaptations/wikidata --------------------------------------------------
# Work 1 (Kivineitsyt) has no elokuva / tv-sarja tag; its links and tags are put back afterwards.
DUNE_FULL = AdaptationData(**{**DUNE.__dict__, 'tmdb_id': 'movie/841',
                              'ext_ids': {'elonet': '115493', 'archive': 'lost_world'}})


@pytest.fixture
def work1(admin_client):
    saved = admin_client.get('/api/works/1').json
    _clean_rows()
    yield
    admin_client.put('/api/works', data={'data': saved})
    admin_client.delete('/api/work/1/tags/401')
    admin_client.delete('/api/work/1/tags/424')
    _clean_rows()


def _add(client, qid, save, work=1):
    return client.post(f'/api/works/{work}/adaptations/wikidata', data={'qid': qid, 'save': save})


def test_add_preview_lists_links_and_tag_and_saves_nothing(admin_client, work1, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: DUNE_FULL))
    resp = _add(admin_client, 'Q114819', False)
    assert resp.status_code == 200, resp.response.get_data(as_text=True)
    body = resp.json
    assert (body['qid'], body['kind'], body['title_fi'], body['orig_title'], body['year_start']) == \
        ('Q114819', 'film', 'Dyyni', 'Dune', 1984)
    assert body['directors'] == ['David Lynch'] and body['existing'] is False and body['saved'] is False
    assert [l['source'] for l in body['links_to_add']] == ['wikidata', 'tmdb', 'imdb', 'elonet', 'archive']
    assert body['tag_to_add'] == 'elokuva'
    work = admin_client.get('/api/works/1').json
    assert not any('wikidata' in l['link'] for l in work['links'])
    assert not any(t['id'] == 401 for t in work['tags'])


def test_add_save_adds_links_tag_and_line(admin_client, work1, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: DUNE_FULL))
    resp = _add(admin_client, 'Q114819', True)
    assert resp.status_code == 200 and resp.json['saved'] is True
    work = admin_client.get('/api/works/1').json
    links = {l['link']: l['description'] for l in work['links']}
    assert links['https://www.wikidata.org/wiki/Q114819'] == 'Wikidata'
    assert links['https://www.themoviedb.org/movie/841'] == 'TMDb'
    assert links['https://www.imdb.com/title/tt0087182/'] == 'IMDb'
    assert links['https://elonet.finna.fi/Record/kavi.elonet_elokuva_115493'] == 'Elonet'
    assert links['https://archive.org/details/lost_world'] == 'Internet Archive'
    assert any(t['id'] == 401 for t in work['tags'])
    lines = admin_client.get('/api/works/1/adaptations').json
    assert len(lines) == 1
    assert [l['source'] for l in lines[0]['links']] == ['tmdb', 'wikidata', 'imdb', 'elonet', 'archive']


ACCOMPLICE = AdaptationData(kind='ep', orig_title='The Accomplice', title_fi=None, year_start=1960,
                            year_end=None, running=False, series='Moment of Fear', imdb_id='tt0650383')


def test_add_tv_episode_tags_tv_sarja_and_shows_its_series(admin_client, work1, monkeypatch):
    """ One episode (Moment of Fear: The Accomplice, based on Conjure Wife) is added like a film,
    tagged tv-sarja, and its line names the series. """
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: ACCOMPLICE))
    body = _add(admin_client, 'Q142121972', True).json
    assert (body['kind'], body['series'], body['tag_to_add']) == ('ep', 'Moment of Fear', 'tv-sarja')
    work = admin_client.get('/api/works/1').json
    assert any(t['id'] == 424 for t in work['tags'])
    [line] = admin_client.get('/api/works/1/adaptations').json
    assert (line['kind'], line['orig_title'], line['series'], line['year_start']) == \
        ('ep', 'The Accomplice', 'Moment of Fear', 1960)


WAR_OF_THE_WORLDS = AdaptationData(kind='rad', orig_title='The War of the Worlds', title_fi='Maailmojen sota',
                                   year_start=1938, year_end=None, running=False,
                                   series='The Mercury Theatre on the Air', channels=['CBS Radio'])


def _tag_id(name):
    session = new_session()
    try:
        return session.query(Tag).filter_by(name=name).one().id
    finally:
        session.close()


def test_add_radio_play_tags_kuunnelma(admin_client, work1, monkeypatch):
    """ A radio play adds the kuunnelma tag (migration 062, found by name), which then shows the line. """
    kuunnelma = _tag_id('kuunnelma')
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: WAR_OF_THE_WORLDS))
    try:
        body = _add(admin_client, 'Q24958', True).json
        assert (body['kind'], body['tag_to_add']) == ('rad', 'kuunnelma')
        assert any(t['id'] == kuunnelma for t in admin_client.get('/api/works/1').json['tags'])
        [line] = admin_client.get('/api/works/1/adaptations').json
        assert (line['kind'], line['series'], line['channels']) == \
            ('rad', 'The Mercury Theatre on the Air', ['CBS Radio'])
    finally:
        admin_client.delete(f'/api/work/1/tags/{kuunnelma}')


@pytest.mark.parametrize('present', [DUNE_TMDB, DUNE_IMDB, DUNE_WIKIDATA])
def test_add_existing_adds_only_missing(admin_client, work1, monkeypatch, present):
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: DUNE_FULL))
    _set_links(admin_client, 1, [present])
    body = _add(admin_client, 'Q114819', True).json
    assert body['existing'] is True
    added = {l['url'] for l in body['links_to_add']}
    assert len(added) == 4
    work = admin_client.get('/api/works/1').json
    # nothing twice: each source once
    assert len([l for l in work['links'] if 'themoviedb.org' in l['link']]) == 1
    assert len([l for l in work['links'] if 'imdb.com' in l['link']]) == 1
    assert len(admin_client.get('/api/works/1/adaptations').json) == 1


def test_add_series_gets_tv_tag(admin_client, work1, monkeypatch):
    got = AdaptationData(kind='tv', orig_title='Game of Thrones', title_fi=None, year_start=2011, year_end=2019,
                         running=False, channels=['HBO'], imdb_id='tt0944947', tmdb_id='tv/1399')
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: got))
    assert _add(admin_client, 'Q23572', False).json['tag_to_add'] == 'tv-sarja'


@pytest.mark.parametrize('text', ['q114819', ' Q114819 ', 'https://www.wikidata.org/wiki/Q114819',
                                  'www.wikidata.org/wiki/Q114819', 'https://www.wikidata.org/wiki/Q114819?uselang=fi',
                                  'https://m.wikidata.org/wiki/Q114819#P31'])
def test_add_qid_forms(admin_client, work1, monkeypatch, text):
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: DUNE_FULL))
    resp = _add(admin_client, text, False)
    assert resp.status_code == 200 and resp.json['qid'] == 'Q114819'


@pytest.mark.parametrize('text', ['', 'Dune', '114819', 'https://example.com/Q1'])
def test_add_bad_qid_400(admin_client, work1, text):
    resp = _add(admin_client, text, False)
    assert resp.status_code == 400
    assert 'Wikidata-tunniste' in resp.json['msg']


def test_add_not_a_film_400_nothing_saved(admin_client, work1, monkeypatch):
    def book(qid):
        raise NotAnAdaptation('ei elokuva eikä sarja: Q190192')
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=book))
    resp = _add(admin_client, 'Q190192', True)
    assert resp.status_code == 400 and resp.json['msg'].startswith('ei elokuva eikä sarja')
    assert not any('wikidata' in l['link'] for l in admin_client.get('/api/works/1').json['links'])


def test_add_wikidata_down_502(admin_client, work1, monkeypatch):
    def down(qid):
        raise AdaptationReadError('timeout')
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=down))
    assert _add(admin_client, 'Q114819', False).status_code == 502


def test_add_fills_ext_ids_of_a_row_read_before(admin_client, work1, monkeypatch):
    # a Wikidata row read before migration 056 has no ext_ids; Lisää sovitus must not leave its Elonet/IA links alone
    session = new_session()
    session.add(Adaptation(source='wikidata', source_id='Q114819', kind='film', orig_title='Dune', title_fi='Dyyni',
                           year_start=1984, directors=['David Lynch'], imdb_id='tt0087182', tmdb_id='movie/841',
                           ext_ids={}, fetched_at=datetime.datetime(2026, 12, 1)))
    session.commit()
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: DUNE_FULL))
    assert _add(admin_client, 'Q114819', True).json['saved'] is True
    lines = admin_client.get('/api/works/1/adaptations').json
    assert len(lines) == 1
    assert {l['source'] for l in lines[0]['links']} >= {'wikidata', 'elonet', 'archive'}


def test_add_reads_wikidata_once_per_save(admin_client, work1, monkeypatch):
    readers = Readers(wikidata=lambda qid: DUNE_FULL)
    monkeypatch.setattr(impl, 'default_readers', readers)
    _add(admin_client, 'Q114819', True)
    assert [c for c in readers.calls if c[0] == 'wikidata'] == [('wikidata', 'Q114819')]


def test_archive_link_joins_by_any_of_the_items_copies(admin_client, restore, monkeypatch):
    # the admin linked another listed copy than the one chosen
    with_ext = AdaptationData(**{**DUNE.__dict__, 'ext_ids': {'archive': 'lost_world', 'archive_ids': 'lost_world other_copy'}})
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: with_ext))
    _set_links(admin_client, 2949, [DUNE_WIKIDATA, 'https://archive.org/details/other_copy'])
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert len(lines) == 1 and [l['source'] for l in lines[0]['links']] == ['wikidata', 'archive']


def test_add_needs_admin(client):
    resp = client.post('/api/works/1/adaptations/wikidata', json={'qid': 'Q114819', 'save': True})
    assert resp.status_code in (401, 403)


def test_unknown_work_404(client):
    assert client.get('/api/works/99999999/adaptations').status_code == 404


# --- Wikipedia links (2026-12-06): an adaptation link only when its row is stored ---------------------------

def _store_wikipedia_row(source_id, data, error=None):
    """ A Wikipedia article stored as a film or series, as Lisää sovitus will store it. """
    session = new_session()
    session.add(Adaptation(source='wikipedia', source_id=source_id, kind=data.kind,
                           orig_title=data.orig_title, title_fi=data.title_fi,
                           year_start=data.year_start, year_end=data.year_end, running=data.running,
                           directors=data.directors, channels=data.channels, imdb_id=data.imdb_id,
                           tmdb_id=data.tmdb_id, ext_ids=data.ext_ids, error=error,
                           fetched_at=datetime.datetime.now()))
    session.commit()


DUNE_BY_WIKIPEDIA = AdaptationData(**{**DUNE.__dict__, 'ext_ids': {'wikidata': 'Q114819', '_v': '1'}})


def test_book_wikipedia_article_is_an_ordinary_link(admin_client, restore, monkeypatch):
    """ A tagged work's Wikipedia link with no stored row (the book's own article) is never read. """
    readers = Readers()
    monkeypatch.setattr(impl, 'default_readers', readers)
    _set_links(admin_client, 2949, [NOVEL_WIKIPEDIA])
    assert readers.calls == [] and _rows() == {}
    assert admin_client.get('/api/works/2949/adaptations').json == []
    assert [x['link'] for x in admin_client.get('/api/works/2949').json['links']] == [NOVEL_WIKIPEDIA]


def test_stored_wikipedia_article_is_a_line(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _store_wikipedia_row(DUNE_WIKIPEDIA_ID, DUNE_BY_WIKIPEDIA)
    # a variant of the address: spaces, the mobile host, a fragment
    _set_links(admin_client, 2949, ['https://fi.m.wikipedia.org/wiki/Dyyni (vuoden 1984 elokuva)#Juoni'])
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert len(lines) == 1
    line = lines[0]
    assert line['key'] == f'wikipedia:{DUNE_WIKIPEDIA_ID}'
    assert line['links'] == [{'source': 'wikipedia', 'url': DUNE_WIKIPEDIA}]
    assert (line['title_fi'], line['read'], line['tmdb_data']) == ('Dyyni', True, False)
    assert 2949 in [w['id'] for w in admin_client.get('/api/adaptations').json]


def test_wikipedia_joins_the_tmdb_line(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _store_wikipedia_row(DUNE_WIKIPEDIA_ID, DUNE_BY_WIKIPEDIA)
    _set_links(admin_client, 2949, [DUNE_TMDB, DUNE_WIKIPEDIA])
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert len(lines) == 1
    assert lines[0]['key'] == 'tmdb:movie/841'
    assert [x['source'] for x in lines[0]['links']] == ['tmdb', 'wikipedia']


def test_wikidata_link_joins_the_wikipedia_line_of_its_item(admin_client, restore, monkeypatch):
    """ No IMDb or TMDb id to join by: the Wikidata link finds the line through the article's item. """
    no_ids = AdaptationData(**{**DUNE.__dict__, 'imdb_id': None})
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: no_ids))
    _store_wikipedia_row(DUNE_WIKIPEDIA_ID, AdaptationData(**{**DUNE_BY_WIKIPEDIA.__dict__, 'imdb_id': None}))
    _set_links(admin_client, 2949, [DUNE_WIKIDATA, DUNE_WIKIPEDIA])
    lines = admin_client.get('/api/works/2949/adaptations').json
    assert len(lines) == 1
    assert [x['source'] for x in lines[0]['links']] == ['wikipedia', 'wikidata']


def test_rejected_wikipedia_row_is_no_line(admin_client, restore, monkeypatch):
    """ A stored article whose item later stopped being a film or series drops out. """
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _store_wikipedia_row(DUNE_WIKIPEDIA_ID, DUNE_BY_WIKIPEDIA, error='ei elokuva eikä sarja: Q114819')
    _set_links(admin_client, 2949, [DUNE_WIKIPEDIA])
    assert admin_client.get('/api/works/2949/adaptations').json == []


def test_running_wikipedia_series_is_refreshed_through_its_reader(admin_client, restore):
    got = AdaptationData(**{**DUNE_BY_WIKIPEDIA.__dict__, 'kind': 'tv', 'running': True})
    _store_wikipedia_row(DUNE_WIKIPEDIA_ID, got)
    session = new_session()
    row = session.query(Adaptation).filter_by(source='wikipedia', source_id=DUNE_WIKIPEDIA_ID).one()
    row.fetched_at = datetime.datetime.now() - datetime.timedelta(days=31)
    session.commit()
    readers = Readers(wikipedia=lambda sid: got)
    impl.refresh(session, datetime.datetime.now(), readers=readers())
    assert ('wikipedia', DUNE_WIKIPEDIA_ID) in readers.calls


# --- Lisää sovitus stores the Wikipedia article (2026-12-06) ------------------------------------------------

DUNE_EN_ID = 'en:Dune_(1984_film)'
DUNE_WP_FULL = AdaptationData(**{**DUNE_FULL.__dict__,
                                 'ext_ids': {**DUNE_FULL.ext_ids, '_v': '1', 'wikipedia': DUNE_WIKIPEDIA_ID}})


def _wikipedia_rows():
    session = new_session()
    return {r.source_id: r for r in session.query(Adaptation).filter(Adaptation.source == 'wikipedia').all()}


def test_add_stores_the_finnish_article_instead_of_wikidata(admin_client, work1, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: DUNE_WP_FULL))
    body = _add(admin_client, 'Q114819', True).json
    assert [x['source'] for x in body['links_to_add']] == ['wikipedia', 'tmdb', 'imdb', 'elonet', 'archive']
    links = {x['link']: x['description'] for x in admin_client.get('/api/works/1').json['links']}
    assert links[DUNE_WIKIPEDIA] == 'Wikipedia'
    assert not any('wikidata.org' in url for url in links)
    row = _wikipedia_rows()[DUNE_WIKIPEDIA_ID]
    assert (row.kind, row.title_fi, row.ext_ids['wikidata']) == ('film', 'Dyyni', 'Q114819')
    lines = admin_client.get('/api/works/1/adaptations').json
    assert len(lines) == 1
    assert [x['source'] for x in lines[0]['links']] == ['tmdb', 'wikipedia', 'imdb', 'elonet', 'archive']


def test_add_stores_the_english_article_when_there_is_no_finnish_one(admin_client, work1, monkeypatch):
    en = AdaptationData(**{**DUNE_FULL.__dict__, 'ext_ids': {'_v': '1', 'wikipedia': DUNE_EN_ID}})
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: en))
    body = _add(admin_client, 'Q114819', True).json
    assert body['links_to_add'][0] == {'source': 'wikipedia', 'url': 'https://en.wikipedia.org/wiki/Dune_(1984_film)'}
    assert DUNE_EN_ID in _wikipedia_rows()


def test_add_without_article_keeps_the_wikidata_link(admin_client, work1, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: DUNE_FULL))
    body = _add(admin_client, 'Q114819', True).json
    assert body['links_to_add'][0] == {'source': 'wikidata', 'url': 'https://www.wikidata.org/wiki/Q114819'}
    assert _wikipedia_rows() == {}


def test_add_when_the_work_has_the_wikidata_link_adds_the_article(admin_client, work1, monkeypatch):
    """ An adaptation added before 2026-12-06: the article joins it, the Wikidata link stays (the conversion
    script tidies it). """
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: DUNE_WP_FULL))
    _set_links(admin_client, 1, [DUNE_WIKIDATA])
    body = _add(admin_client, 'Q114819', True).json
    assert body['existing'] is True
    assert body['links_to_add'][0]['source'] == 'wikipedia'
    lines = admin_client.get('/api/works/1/adaptations').json
    assert len(lines) == 1
    assert {'wikipedia', 'wikidata'} <= {x['source'] for x in lines[0]['links']}


def test_add_when_the_work_has_the_article_is_existing(admin_client, work1, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: DUNE_WP_FULL))
    _store_wikipedia_row(DUNE_WIKIPEDIA_ID, DUNE_BY_WIKIPEDIA)
    _set_links(admin_client, 1, [DUNE_WIKIPEDIA])
    body = _add(admin_client, 'Q114819', False).json
    assert body['existing'] is True
    assert 'wikipedia' not in [x['source'] for x in body['links_to_add']]


@pytest.mark.parametrize('text', [DUNE_WIKIPEDIA, 'fi.wikipedia.org/wiki/Dyyni (vuoden 1984 elokuva)',
                                  'https://fi.m.wikipedia.org/wiki/Dyyni_%28vuoden_1984_elokuva%29#Juoni'])
def test_add_from_a_wikipedia_address(admin_client, work1, monkeypatch, text):
    by_article = AdaptationData(**{**DUNE_WP_FULL.__dict__,
                                   'ext_ids': {**DUNE_WP_FULL.ext_ids, 'wikidata': 'Q114819'}})
    readers = Readers(wikipedia=lambda sid: by_article)
    monkeypatch.setattr(impl, 'default_readers', readers)
    resp = _add(admin_client, text, False)
    assert resp.status_code == 200, resp.response.get_data(as_text=True)
    assert resp.json['qid'] == 'Q114819'
    assert readers.calls == [('wikipedia', DUNE_WIKIPEDIA_ID)]


def test_add_from_a_book_article_400(admin_client, work1, monkeypatch):
    def book(sid):
        raise NotAnAdaptation('ei elokuva eikä sarja: Q190192')
    monkeypatch.setattr(impl, 'default_readers', Readers(wikipedia=book))
    resp = _add(admin_client, NOVEL_WIKIPEDIA, True)
    assert resp.status_code == 400 and resp.json['msg'].startswith('ei elokuva eikä sarja')
    assert _wikipedia_rows() == {}


@pytest.mark.parametrize('text', ['https://sv.wikipedia.org/wiki/Dune', 'https://fi.wikipedia.org/w/index.php?title=Dyyni'])
def test_add_other_wikipedia_addresses_400(admin_client, work1, text):
    resp = _add(admin_client, text, False)
    assert resp.status_code == 400
    assert 'Wikipedia-osoite' in resp.json['msg']


# --- Muokkaa sovituksia (2026-12-06): edit data, save a line, remove a line ---------------------------------

OTHER_IMDB = 'https://www.imdb.com/title/tt1234567/'
TMDB_841 = 'https://www.themoviedb.org/movie/841'


def _edit(client, work=2949):
    return client.get(f'/api/works/{work}/adaptations/edit')


def _save(client, key, links, overrides=None, work=2949):
    return client.put(f'/api/works/{work}/adaptations',
                      data={'key': key, 'links': links, 'overrides': overrides or {}})


def _remove(client, key, remove_tag=False, work=2949):
    return client.post(f'/api/works/{work}/adaptations/remove', data={'key': key, 'remove_tag': remove_tag})


def _lines(client, work=2949):
    return client.get(f'/api/works/{work}/adaptations').json


def _log_fields(work_id):
    from app.orm_decl import Log
    session = new_session()
    return [r.field_name for r in session.query(Log).filter(Log.table_name == 'Teos', Log.table_id == work_id)]


def test_override_shows_on_the_line_and_the_source_values_stay(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])
    resp = _save(admin_client, 'tmdb:movie/841', [TMDB_841], {'directors': ['D. Lynch'], 'year_start': 1985})
    assert resp.status_code == 200, resp.response.get_data(as_text=True)
    line = _lines(admin_client)[0]
    assert (line['directors'], line['year_start'], line['title_fi']) == (['D. Lynch'], 1985, 'Dyyni')
    assert line['overridden'] == ['directors', 'year_start']
    assert line['target'] == {'source': 'tmdb', 'source_id': 'movie/841'}
    edit = _edit(admin_client).json[0]
    assert edit['source_data']['directors'] == ['David Lynch'] and edit['source_data']['year_start'] == 1984
    assert edit['overrides'] == {'directors': ['D. Lynch'], 'year_start': 1985}
    assert 'Sovitus' in _log_fields(2949)


def test_empty_overrides_reset_to_the_source(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])
    _save(admin_client, 'tmdb:movie/841', [TMDB_841], {'directors': []})
    assert _lines(admin_client)[0]['directors'] == []
    _save(admin_client, 'tmdb:movie/841', [TMDB_841], {})
    line = _lines(admin_client)[0]
    assert line['directors'] == ['David Lynch'] and line['overridden'] == []


def test_overrides_survive_a_reread(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])
    _save(admin_client, 'tmdb:movie/841', [TMDB_841], {'title_fi': 'Dyyni (1984)'})
    impl.read_source_item(new_session(), 'tmdb', 'movie/841', readers=Readers()())
    assert _rows()['movie/841'].overrides == {'title_fi': 'Dyyni (1984)'}
    assert _lines(admin_client)[0]['title_fi'] == 'Dyyni (1984)'


def test_overrides_on_the_article_still_apply_after_a_tmdb_link_joins(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _store_wikipedia_row(DUNE_WIKIPEDIA_ID, DUNE_BY_WIKIPEDIA)
    _set_links(admin_client, 2949, [DUNE_WIKIPEDIA])
    _save(admin_client, f'wikipedia:{DUNE_WIKIPEDIA_ID}', [DUNE_WIKIPEDIA], {'directors': ['D. Lynch']})
    # the TMDb link added in the ordinary work form: the line's key changes
    _set_links(admin_client, 2949, [DUNE_WIKIPEDIA, DUNE_TMDB])
    line = _lines(admin_client)[0]
    assert line['key'] == 'tmdb:movie/841' and line['directors'] == ['D. Lynch']


def test_imdb_only_episode_gets_its_series_by_hand(admin_client, restore, monkeypatch):
    """ An episode with no Wikidata item: its IMDb link, and type, title, series and year typed by hand. """
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_IMDB])
    resp = _save(admin_client, 'imdb:tt0087182', [DUNE_IMDB],
                 {'kind': 'ep', 'orig_title': 'The Accomplice', 'series': ' Moment of Fear ', 'year_start': 1960})
    assert resp.status_code == 200, resp.response.get_data(as_text=True)
    line = _lines(admin_client)[0]
    assert (line['kind'], line['orig_title'], line['series'], line['year_start']) == \
        ('ep', 'The Accomplice', 'Moment of Fear', 1960)
    assert 'series' in line['overridden']
    edit = _edit(admin_client).json[0]
    assert edit['source_data']['series'] is None and edit['overrides']['series'] == 'Moment of Fear'
    session = new_session()
    try:
        session.query(Adaptation).filter_by(source='imdb', source_id='tt0087182').delete()
        session.commit()
    finally:
        session.close()


CHAPARDEURS_WIKIDATA = 'https://www.wikidata.org/wiki/Q135968437'
# Les Chapardeurs on Wikidata: no TMDb or IMDb id, so nothing ties it to the TMDb line by itself
CHAPARDEURS = AdaptationData(kind='tv', orig_title='Les Chapardeurs', title_fi=None, year_start=2025,
                             year_end=None, running=False)


def test_links_saved_on_one_card_stay_one_line(admin_client, restore, monkeypatch):
    """ A TMDb link added on the card of a Wikidata line that names no TMDb or IMDb id joins that line
    (adaptation.joined_to) instead of standing alone; a re-read keeps the join; dropping the link splits them. """
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: CHAPARDEURS))
    _set_links(admin_client, 2949, [CHAPARDEURS_WIKIDATA])
    assert [ln['key'] for ln in _lines(admin_client)] == ['wikidata:Q135968437']
    resp = _save(admin_client, 'wikidata:Q135968437', [CHAPARDEURS_WIKIDATA, TMDB_841])
    assert resp.status_code == 200, resp.response.get_data(as_text=True)
    [line] = _lines(admin_client)
    assert line['key'] == 'tmdb:movie/841'
    assert sorted(x['source'] for x in line['links']) == ['tmdb', 'wikidata']
    assert _rows()['Q135968437'].joined_to == 'tmdb:movie/841'
    impl.read_source_item(new_session(), 'wikidata', 'Q135968437', readers=Readers(wikidata=lambda qid: CHAPARDEURS)())
    assert [ln['key'] for ln in _lines(admin_client)] == ['tmdb:movie/841']
    # the card saved without the TMDb link: the Wikidata line stands alone again
    _save(admin_client, 'tmdb:movie/841', [CHAPARDEURS_WIKIDATA])
    assert [ln['key'] for ln in _lines(admin_client)] == ['wikidata:Q135968437']


def test_a_card_joins_an_imdb_link_the_source_does_not_know(admin_client, restore, monkeypatch):
    """ Never-read links (IMDb) join too: the join is kept on a row made only for it. """
    monkeypatch.setattr(impl, 'default_readers', Readers(wikidata=lambda qid: CHAPARDEURS))
    _set_links(admin_client, 2949, [CHAPARDEURS_WIKIDATA])
    imdb = 'https://www.imdb.com/title/tt1234567/'
    assert _save(admin_client, 'wikidata:Q135968437', [CHAPARDEURS_WIKIDATA, imdb]).status_code == 200
    [line] = _lines(admin_client)
    assert line['key'] == 'wikidata:Q135968437' and line['orig_title'] == 'Les Chapardeurs'
    assert sorted(x['source'] for x in line['links']) == ['imdb', 'wikidata']


def test_imdb_only_line_gets_details_by_hand(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_IMDB])
    resp = _save(admin_client, 'imdb:tt0087182', [DUNE_IMDB],
                 {'kind': 'film', 'orig_title': 'Dune', 'year_start': 1984})
    assert resp.status_code == 200, resp.response.get_data(as_text=True)
    line = _lines(admin_client)[0]
    assert (line['read'], line['kind'], line['orig_title']) == (True, 'film', 'Dune')
    session = new_session()
    row = session.query(Adaptation).filter_by(source='imdb', source_id='tt0087182').one()
    try:
        assert row.fetched_at is None
        assert row not in impl.due_for_refresh(session, datetime.datetime.now() + datetime.timedelta(days=400))
    finally:
        session.delete(row)
        session.commit()


@pytest.mark.parametrize('links, overrides, text', [
    ([TMDB_841, 'https://example.com/x'], {}, 'https://example.com/x'),
    ([], {}, 'linkki'),
    ([TMDB_841], {'budget': 1}, 'budget'),
    ([TMDB_841], {'year_start': '1984'}, 'year_start'),
    ([TMDB_841], {'kind': 'play'}, 'kind'),
    ([TMDB_841], {'directors': 'David Lynch'}, 'directors'),
    ([TMDB_841], {'series': 3}, 'series'),
])
def test_save_refuses_bad_input(admin_client, restore, monkeypatch, links, overrides, text):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])
    resp = _save(admin_client, 'tmdb:movie/841', links, overrides)
    assert resp.status_code == 400 and text in resp.json['msg']
    assert [x['link'] for x in admin_client.get('/api/works/2949').json['links']] == [DUNE_TMDB]


def test_stale_key_409(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])
    assert _save(admin_client, 'tmdb:movie/999', [TMDB_841]).status_code == 409
    assert _remove(admin_client, 'tmdb:movie/999').status_code == 409
    assert [x['link'] for x in admin_client.get('/api/works/2949').json['links']] == [DUNE_TMDB]


def test_add_by_link(admin_client, restore, monkeypatch):
    readers = Readers()
    monkeypatch.setattr(impl, 'default_readers', readers)
    _set_links(admin_client, 2949, [])
    resp = _save(admin_client, None, ['themoviedb.org/movie/841-dune'])
    assert resp.status_code == 200, resp.response.get_data(as_text=True)
    assert ('tmdb', 'movie/841') in readers.calls
    links = {x['link']: x['description'] for x in admin_client.get('/api/works/2949').json['links']}
    assert links == {TMDB_841: 'TMDb'}
    assert [x['key'] for x in _lines(admin_client)] == ['tmdb:movie/841']
    assert 'Linkit' in _log_fields(2949)


def test_new_wikipedia_link_is_read_and_stored(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers(wikipedia=lambda sid: DUNE_BY_WIKIPEDIA))
    _set_links(admin_client, 2949, [])
    assert _save(admin_client, None, [DUNE_WIKIPEDIA]).status_code == 200
    assert DUNE_WIKIPEDIA_ID in _wikipedia_rows()
    assert [x['key'] for x in _lines(admin_client)] == [f'wikipedia:{DUNE_WIKIPEDIA_ID}']


def test_new_wikipedia_link_to_a_book_400(admin_client, restore, monkeypatch):
    def book(sid):
        raise NotAnAdaptation('ei elokuva eikä sarja: Q190192')
    monkeypatch.setattr(impl, 'default_readers', Readers(wikipedia=book))
    _set_links(admin_client, 2949, [DUNE_TMDB])
    resp = _save(admin_client, 'tmdb:movie/841', [TMDB_841, NOVEL_WIKIPEDIA])
    assert resp.status_code == 400 and resp.json['msg'].startswith('ei elokuva eikä sarja')
    assert [x['link'] for x in admin_client.get('/api/works/2949').json['links']] == [DUNE_TMDB]
    assert _wikipedia_rows() == {}


def test_removing_a_link_removes_every_variant(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB, DUNE_IMDB, 'https://m.imdb.com/title/tt0087182/?ref_=x'])
    assert _save(admin_client, 'tmdb:movie/841', [TMDB_841]).status_code == 200
    assert [x['link'] for x in admin_client.get('/api/works/2949').json['links']] == [DUNE_TMDB]


def test_remove_one_line_keeps_the_others_and_the_tag(admin_client, restore, monkeypatch):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB, OTHER_IMDB])
    assert _remove(admin_client, 'imdb:tt1234567', remove_tag=True).status_code == 200
    assert [x['key'] for x in _lines(admin_client)] == ['tmdb:movie/841']
    assert any(t['id'] == 401 for t in admin_client.get('/api/works/2949').json['tags'])


@pytest.mark.parametrize('remove_tag', [True, False])
def test_remove_the_last_line(admin_client, restore, monkeypatch, remove_tag):
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])
    assert _remove(admin_client, 'tmdb:movie/841', remove_tag=remove_tag).status_code == 200
    work = admin_client.get('/api/works/2949').json
    assert work['links'] == []
    assert any(t['id'] == 401 for t in work['tags']) is not remove_tag


def test_shared_adaptation(admin_client, restore, monkeypatch):
    """ Overrides belong to the adaptation; removal belongs to the work. """
    monkeypatch.setattr(impl, 'default_readers', Readers())
    _set_links(admin_client, 2949, [DUNE_TMDB])
    _set_links(admin_client, 3272, [DUNE_TMDB])
    assert _edit(admin_client).json[0]['work_count'] == 2
    _save(admin_client, 'tmdb:movie/841', [TMDB_841], {'title_fi': 'Dyyni!'})
    assert _lines(admin_client, 3272)[0]['title_fi'] == 'Dyyni!'
    _remove(admin_client, 'tmdb:movie/841')
    assert _lines(admin_client, 2949) == []
    assert [x['key'] for x in _lines(admin_client, 3272)] == ['tmdb:movie/841']


def test_edit_routes_need_admin(client):
    assert _edit(client).status_code in (401, 403, 422)
    assert _save(client, None, [TMDB_841]).status_code in (401, 403, 422)
    assert _remove(client, 'tmdb:movie/841').status_code in (401, 403, 422)


def _tag_ids(client, work=1):
    return {t['id'] for t in client.get(f'/api/works/{work}').json['tags']}


def test_first_adaptation_by_link_adds_its_tag(admin_client, work1, monkeypatch):
    """ A work with no adaptations gets one by a TMDb link (no Wikidata needed): the elokuva tag comes with it. """
    monkeypatch.setattr(impl, 'default_readers', Readers(tmdb=lambda sid: DUNE_FULL))
    assert 401 not in _tag_ids(admin_client)
    resp = _save(admin_client, None, [TMDB_841], work=1)
    assert resp.status_code == 200, resp.data
    assert 401 in _tag_ids(admin_client) and 424 not in _tag_ids(admin_client)
    assert [ln['key'] for ln in _lines(admin_client, work=1)] == ['tmdb:movie/841']


def test_first_adaptation_by_link_takes_the_typed_type(admin_client, work1):
    """ An IMDb link tells no type: the Tyyppi typed on the card picks the tag. """
    imdb = 'https://www.imdb.com/title/tt1234567/'
    resp = _save(admin_client, None, [imdb], {'kind': 'tv', 'title_fi': 'Sarja'}, work=1)
    assert resp.status_code == 200, resp.data
    assert 424 in _tag_ids(admin_client) and 401 not in _tag_ids(admin_client)
    [line] = _lines(admin_client, work=1)
    assert line['kind'] == 'tv' and line['title_fi'] == 'Sarja'


def test_first_adaptation_of_no_known_type_is_refused(admin_client, work1):
    """ Without a type there is no tag to add: nothing is saved. """
    imdb = 'https://www.imdb.com/title/tt1234567/'
    resp = _save(admin_client, None, [imdb], work=1)
    assert resp.status_code == 400 and 'Valitse sovitukselle tyyppi' in resp.json['msg']
    assert not _tag_ids(admin_client) & {401, 424}
    assert imdb not in [ln['link'] for ln in admin_client.get('/api/works/1').json['links']]
