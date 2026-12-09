"""Reading adaptation details from TMDb and Wikidata (Sovitukset).

Fixtures in tests/fixtures/adaptations are trimmed real responses, saved by
scripts/capture_adaptation_fixtures.py; no network in the default run.
Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.
"""

import json
import os

import pytest
import requests

from app.adaptation_sources import (AdaptationReadError, NotAnAdaptation,
                                    choose_archive_item, read_derived,
                                    read_tmdb, read_wikidata, read_wikipedia,
                                    resolve_wikipedia, wikidata_fi_label,
                                    wikipedia_articles)

FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures', 'adaptations')


def _fixture(name):
    with open(os.path.join(FIXTURES, name), encoding='utf-8') as f:
        return json.load(f)


class _Response:
    def __init__(self, data, status=200):
        self._data = data
        self.status_code = status

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f'{self.status_code}')


def wikidata_get(qid, status=200):
    """ A stand-in for requests.get serving the entity and its labels. """
    def get(url, params=None, headers=None, timeout=None):
        assert headers and 'sf-bibliografia.fi' in headers['User-Agent']
        assert timeout == 5.0
        if 'Special:EntityData' in url:
            return _Response(_fixture(f'wikidata_{qid}.json'), status)
        return _Response(_fixture(f'wikidata_labels_{qid}.json'))
    return get


def test_wikidata_film():
    data = read_wikidata('Q114819', get=wikidata_get('Q114819'))
    assert data.kind == 'film'
    assert data.orig_title == 'Dune'
    assert data.title_fi == 'Dyyni'
    assert (data.year_start, data.year_end, data.running) == (1984, None, False)
    assert data.directors == ['David Lynch']
    assert data.channels == []
    assert data.imdb_id == 'tt0087182'


def test_wikidata_ended_series():
    data = read_wikidata('Q23572', get=wikidata_get('Q23572'))
    assert data.kind == 'tv'
    assert data.orig_title == 'Game of Thrones'
    # the Finnish label is the original title: no Finnish title
    assert data.title_fi is None
    assert (data.year_start, data.year_end, data.running) == (2011, 2019, False)
    assert data.channels == ['HBO']
    assert data.imdb_id == 'tt0944947'


def test_wikidata_series_with_a_tmdb_movie_id_joins_the_tmdb_series():
    """ Hitchhiker's Guide 1981 is a TV series on Wikidata but carries both
    a TMDb movie id and a TMDb series id: the series id is the one that
    matches. """
    data = read_wikidata('Q847094', get=wikidata_get('Q847094'))
    assert data.kind == 'tv'
    assert data.tmdb_id == 'tv/2048'


def test_wikidata_animated_television_series_class():
    """ Watership Down 1999: Q117467246 'animated television series' only. """
    data = read_wikidata('Q477516', get=wikidata_get('Q477516'))
    assert data.kind == 'tv'
    assert data.title_fi == 'Ruohometsän kansa'
    assert (data.year_start, data.year_end) == (1999, 2001)
    assert data.tmdb_id == 'tv/11690'


def test_wikidata_anime_film_class():
    """ Tales from Earthsea 2006: Q20650540 'anime film' only. """
    data = read_wikidata('Q721737', get=wikidata_get('Q721737'))
    assert data.kind == 'film'
    assert data.title_fi == 'Maameren tarinat'
    assert data.year_start == 2006
    assert data.tmdb_id == 'movie/37933'


def test_wikidata_tv_episode():
    """ Moment of Fear: The Accomplice (1960), one episode based on Conjure
    Wife: kind 'ep', the series named, the year from its air date. """
    data = read_wikidata('Q142121972', get=wikidata_get('Q142121972'))
    assert data.kind == 'ep'
    assert data.orig_title == 'The Accomplice'
    assert data.title_fi is None
    assert data.series == 'Moment of Fear'
    assert (data.year_start, data.year_end, data.running) == (1960, None, False)
    assert data.imdb_id == 'tt0650383'
    assert data.tmdb_id is None


def test_wikidata_radio_play():
    """ The War of the Worlds 1938: a radio drama, an episode of The Mercury
    Theatre on the Air; first broadcast (P1191) gives the year, its
    distributor (P750) stands in for a channel. """
    data = read_wikidata('Q24958', get=wikidata_get('Q24958'))
    assert data.kind == 'rad'
    assert (data.orig_title, data.title_fi) == ('The War of the Worlds', 'Maailmojen sota')
    assert data.series == 'The Mercury Theatre on the Air'
    assert data.channels == ['CBS Radio']
    assert (data.year_start, data.year_end, data.running) == (1938, None, False)
    assert data.tmdb_id is None


def test_wikidata_radio_drama_series():
    """ Hitchhiker's Guide 1978: a radio drama series with only its first
    broadcast; no end date is not 'still on air'. """
    data = read_wikidata('Q3521267', get=wikidata_get('Q3521267'))
    assert data.kind == 'rad'
    assert data.title_fi == 'Linnunradan käsikirja liftareille'
    assert data.series is None
    assert data.channels == ['BBC Radio 4']
    assert (data.year_start, data.year_end, data.running) == (1978, None, False)


def test_wikidata_novel_rejected():
    with pytest.raises(NotAnAdaptation) as e:
        read_wikidata('Q190192', get=wikidata_get('Q190192'))
    assert str(e.value).startswith('ei elokuva eikä sarja')


def test_wikidata_http_error_raises():
    with pytest.raises(AdaptationReadError):
        read_wikidata('Q114819', get=wikidata_get('Q114819', status=503))


def test_wikidata_timeout_raises():
    def get(*args, **kwargs):
        raise requests.Timeout('read timed out')
    with pytest.raises(AdaptationReadError):
        read_wikidata('Q114819', get=get)


def test_wikidata_fi_label():
    assert wikidata_fi_label('Q114819', get=wikidata_get('Q114819')) == 'Dyyni'
    assert wikidata_fi_label('Q23572', get=wikidata_get('Q23572')) == 'Game of Thrones'


def test_tmdb_without_key_raises():
    # no request at all without a key: a save then stores this as the error
    def get(*args, **kwargs):
        raise AssertionError('no request without a key')
    with pytest.raises(AdaptationReadError, match='TMDB_API_KEY'):
        read_tmdb('movie/841', api_key='', get=get)


def tmdb_get(source_id, status=200, calls=None):
    """ A stand-in for requests.get serving a captured TMDb item. """
    def get(url, params=None, headers=None, timeout=None):
        if calls is not None:
            calls.append({'url': url, 'params': params, 'headers': headers})
        assert url == f'https://api.themoviedb.org/3/{source_id}'
        return _Response(_fixture(f"tmdb_{source_id.replace('/', '_')}.json"), status)
    return get


def test_tmdb_film():
    data = read_tmdb('movie/841', api_key='token', get=tmdb_get('movie/841'))
    assert (data.kind, data.orig_title, data.title_fi) == ('film', 'Dune', 'Dyyni')
    assert (data.year_start, data.year_end, data.running) == (1984, None, False)
    assert data.directors == ['David Lynch'] and data.channels == []
    assert data.imdb_id == 'tt0087182' and data.tmdb_id == 'movie/841'


def test_tmdb_film_finnish_title_from_translation():
    data = read_tmdb('movie/693134', api_key='token', get=tmdb_get('movie/693134'))
    assert (data.title_fi, data.orig_title, data.year_start) == ('Dyyni: Osa kaksi', 'Dune: Part Two', 2024)
    assert data.directors == ['Denis Villeneuve']


def test_tmdb_ended_series():
    data = read_tmdb('tv/1399', api_key='token', get=tmdb_get('tv/1399'))
    assert (data.kind, data.orig_title) == ('tv', 'Game of Thrones')
    # the Finnish translation has an empty name: no Finnish title
    assert data.title_fi is None
    assert (data.year_start, data.year_end, data.running) == (2011, 2019, False)
    assert data.channels == ['HBO'] and data.imdb_id == 'tt0944947'


def test_tmdb_running_series():
    data = read_tmdb('tv/94997', api_key='token', get=tmdb_get('tv/94997'))
    assert (data.year_start, data.year_end, data.running) == (2022, None, True)


def test_tmdb_miniseries_finnish_title_and_channel():
    data = read_tmdb('tv/19566', api_key='token', get=tmdb_get('tv/19566'))
    assert (data.title_fi, data.orig_title) == ('Frank Herbertin Dyyni', "Frank Herbert's Dune")
    assert (data.year_start, data.year_end, data.running) == (2000, 2000, False)
    assert data.channels == ['Syfy'] and data.imdb_id == 'tt0142032'


def test_tmdb_token_goes_in_a_header_not_the_address():
    calls = []
    read_tmdb('movie/841', api_key='secret-token', get=tmdb_get('movie/841', calls=calls))
    assert calls[0]['headers']['Authorization'] == 'Bearer secret-token'
    assert 'secret-token' not in calls[0]['url'] and 'secret-token' not in str(calls[0]['params'])


def test_tmdb_404_raises_without_the_token():
    with pytest.raises(AdaptationReadError) as e:
        read_tmdb('movie/841', api_key='secret-token', get=tmdb_get('movie/841', status=404))
    assert 'secret-token' not in str(e.value)


def test_tmdb_timeout_raises():
    def get(*args, **kwargs):
        raise requests.Timeout('read timed out')
    with pytest.raises(AdaptationReadError):
        read_tmdb('tv/1399', api_key='token', get=get)


@pytest.mark.network
def test_live_tmdb():
    from dotenv import dotenv_values
    token = os.environ.get('TMDB_API_KEY') or dotenv_values().get('TMDB_API_KEY')
    if not token:
        pytest.skip('TMDB_API_KEY not set')
    assert read_tmdb('movie/841', api_key=token).year_start == 1984


def test_wikidata_ext_ids_elonet():
    data = read_wikidata('Q114819', get=wikidata_get('Q114819'), archive=lambda ids: None)
    assert data.ext_ids == {'elonet': '115493', '_v': '1', 'wikipedia': 'fi:Dyyni_(vuoden_1984_elokuva)'}


def test_wikidata_ext_ids_archive_chosen_from_the_items_ids():
    asked = []

    def archive(ids):
        asked.append(ids)
        return 'Nosferatu_DVD_quality'
    entity = _fixture('wikidata_Q114819.json')
    entity['entities']['Q114819']['claims']['P724'] = [
        {'mainsnak': {'datavalue': {'value': v}}} for v in ('PhantasmagoriaTheater-Nosferatu1922909', 'Nosferatu_DVD_quality')]

    def get(url, params=None, headers=None, timeout=None):
        return _Response(entity if 'Special:EntityData' in url else _fixture('wikidata_labels_Q114819.json'))
    data = read_wikidata('Q114819', get=get, archive=archive)
    assert asked == [['PhantasmagoriaTheater-Nosferatu1922909', 'Nosferatu_DVD_quality']]
    assert data.ext_ids['archive'] == 'Nosferatu_DVD_quality'


def archive_get(fixture=None, fail=False):
    def get(url, params=None, headers=None, timeout=None):
        if fail:
            raise requests.ConnectionError('down')
        assert url == 'https://archive.org/advancedsearch.php'
        return _Response(_fixture(fixture))
    return get


def test_choose_archive_item_most_downloaded_free_copy():
    # two public-domain copies of Nosferatu: the feature film, not the vlog upload
    ids = ['PhantasmagoriaTheater-Nosferatu1922909', 'Nosferatu_DVD_quality']
    assert choose_archive_item(ids, get=archive_get('archive_search_nosferatu.json')) == 'Nosferatu_DVD_quality'


def test_choose_archive_item_feature_films_without_licence_is_free():
    # Frankenstein 1910 has no licence field but is in IA's curated feature_films
    assert choose_archive_item(['FrankensteinfullMovie'], get=archive_get('archive_search_frankenstein.json')) \
        == 'FrankensteinfullMovie'


def test_choose_archive_item_odd_answers_never_raise():
    odd = {'response': {'docs': ['not a dict', {'identifier': 'a', 'downloads': 'many', 'licenseurl': ['x']},
                                 {'identifier': 'b', 'downloads': None, 'collection': 'feature_films'}]}}

    def get(url, params=None, headers=None, timeout=None):
        return _Response(odd)
    assert choose_archive_item(['a', 'b'], get=get) == 'b'


def test_wikidata_keeps_every_archive_id_for_joining():
    entity = _fixture('wikidata_Q114819.json')
    entity['entities']['Q114819']['claims']['P724'] = [
        {'mainsnak': {'datavalue': {'value': v}}} for v in ('one', 'two')]

    def get(url, params=None, headers=None, timeout=None):
        return _Response(entity if 'Special:EntityData' in url else _fixture('wikidata_labels_Q114819.json'))
    data = read_wikidata('Q114819', get=get, archive=lambda ids: 'two')
    assert data.ext_ids['archive'] == 'two' and data.ext_ids['archive_ids'] == 'one two'


def test_choose_archive_item_none():
    unlicensed = {'response': {'numFound': 1, 'docs': [
        {'identifier': 'x', 'downloads': 9, 'collection': ['opensource_movies']}]}}

    def get(url, params=None, headers=None, timeout=None):
        return _Response(unlicensed)
    assert choose_archive_item(['x'], get=get) is None
    assert choose_archive_item([], get=archive_get(fail=True)) is None
    assert choose_archive_item(['x'], get=archive_get(fail=True)) is None


@pytest.mark.network
def test_live_wikidata():
    data = read_wikidata('Q114819')
    assert data.year_start == 1984 and data.ext_ids.get('elonet') == '115493'


def test_wikidata_tmdb_id():
    # P4947 / P4983: joins a Wikidata line to the work's TMDb line when TMDb itself is unread
    assert read_wikidata('Q114819', get=wikidata_get('Q114819')).tmdb_id == 'movie/841'
    assert read_wikidata('Q23572', get=wikidata_get('Q23572')).tmdb_id == 'tv/1399'


def test_wikidata_merged_item_read_under_its_new_id():
    # Special:EntityData answers a merged item under the item it was merged into
    def get(url, params=None, headers=None, timeout=None):
        if 'Special:EntityData' in url:
            data = _fixture('wikidata_Q114819.json')
            return _Response({'entities': {'Q999114819': data['entities']['Q114819']}})
        return _Response(_fixture('wikidata_labels_Q114819.json'))
    assert read_wikidata('Q114819', get=get).year_start == 1984


# --- Wikipedia links (Sovitukset, 2026-12-06): the article Lisää sovitus stores, and its lookup -------------------

def test_wikidata_gives_the_finnish_article():
    data = read_wikidata('Q114819', get=wikidata_get('Q114819'))
    assert data.ext_ids['wikipedia'] == 'fi:Dyyni_(vuoden_1984_elokuva)'


def test_wikidata_gives_the_english_article_when_there_is_no_finnish_one():
    data = read_wikidata('Q847094', get=wikidata_get('Q847094'))
    assert data.ext_ids['wikipedia'] == "en:The_Hitchhiker's_Guide_to_the_Galaxy_(TV_series)"


def test_wikidata_without_fi_or_en_article_gives_none():
    entity = _fixture('wikidata_Q114819.json')
    entity['entities']['Q114819']['sitelinks'] = {}

    def get(url, params=None, headers=None, timeout=None):
        if 'Special:EntityData' in url:
            return _Response(entity)
        return _Response(_fixture('wikidata_labels_Q114819.json'))
    assert 'wikipedia' not in read_wikidata('Q114819', get=get).ext_ids


def wikipedia_get(page_fixture, status=200):
    """ A stand-in for requests.get serving one Wikipedia page lookup, then the Wikidata item it names. """
    calls = []

    def get(url, params=None, headers=None, timeout=None):
        assert headers and 'sf-bibliografia.fi' in headers['User-Agent']
        assert timeout == 5.0
        calls.append(url)
        if 'wikipedia.org/w/api.php' in url:
            assert params['prop'] == 'pageprops' and params['redirects'] == '1'
            return _Response(_fixture(page_fixture), status)
        qid = next(iter(_fixture(page_fixture)['query']['pages']))['pageprops']['wikibase_item']
        if 'Special:EntityData' in url:
            return _Response(_fixture(f'wikidata_{qid}.json'))
        return _Response(_fixture(f'wikidata_labels_{qid}.json'))
    get.calls = calls
    return get


@pytest.mark.parametrize('source_id, page, qid', [
    ('fi:Dyyni_(vuoden_1984_elokuva)', 'wikipedia_fi_film.json', 'Q114819'),
    ("en:The_Hitchhiker's_Guide_to_the_Galaxy_(TV_series)", 'wikipedia_en_only.json', 'Q847094'),
    ('en:Game_of_thrones', 'wikipedia_redirect.json', 'Q23572'),
])
def test_resolve_wikipedia(source_id, page, qid):
    get = wikipedia_get(page)
    assert resolve_wikipedia(source_id, get=get) == qid
    assert get.calls[0].startswith(f'https://{source_id[:2]}.wikipedia.org/')


def test_resolve_missing_page_is_not_an_adaptation():
    with pytest.raises(NotAnAdaptation):
        resolve_wikipedia('fi:Ei_tällaista_sivua_qq', get=wikipedia_get('wikipedia_missing.json'))


def test_resolve_wikipedia_down():
    def get(url, params=None, headers=None, timeout=None):
        raise requests.ConnectionError('down')
    with pytest.raises(AdaptationReadError) as exp:
        resolve_wikipedia('fi:Dyyni', get=get)
    assert not isinstance(exp.value, NotAnAdaptation)


def test_read_wikipedia_film():
    data = read_wikipedia('fi:Dyyni_(vuoden_1984_elokuva)', get=wikipedia_get('wikipedia_fi_film.json'))
    assert (data.kind, data.title_fi, data.year_start) == ('film', 'Dyyni', 1984)
    assert data.ext_ids['wikidata'] == 'Q114819'


def test_read_wikipedia_book_article_is_not_an_adaptation():
    with pytest.raises(NotAnAdaptation):
        read_wikipedia('fi:Dyyni_(romaani)', get=wikipedia_get('wikipedia_fi_book.json'))


@pytest.mark.parametrize('source_id', ['evil.example/#:Dune', 'sv:Dune', 'fi', ':Dune', 'FI.evil:Dune'])
def test_resolve_wikipedia_only_asks_fi_or_en(source_id):
    """ The request host comes from the id's language: anything but fi or en is refused before any request. """
    def get(url, params=None, headers=None, timeout=None):
        raise AssertionError(f'requested {url}')
    with pytest.raises(NotAnAdaptation):
        resolve_wikipedia(source_id, get=get)


def sitelinks_get(calls, status=200, data=None):
    """ A stand-in for requests.get serving the captured wbgetentities sitelinks answer, filtered to the asked ids. """
    def get(url, params=None, headers=None, timeout=None):
        assert headers and 'sf-bibliografia.fi' in headers['User-Agent']
        assert params['action'] == 'wbgetentities' and params['props'] == 'sitelinks'
        ids = params['ids'].split('|')
        calls.append(ids)
        answer = data if data is not None else _fixture('wikidata_sitelinks.json')
        if 'entities' in answer:
            answer = {**answer, 'entities': {k: v for k, v in answer['entities'].items() if k in ids}}
        return _Response(answer, status)
    return get


def test_wikipedia_articles_fi_else_en_else_none():
    calls = []
    got = wikipedia_articles(['Q114819', 'Q847094', 'Q999999999'], get=sitelinks_get(calls))
    assert got == {'Q114819': 'fi:Dyyni_(vuoden_1984_elokuva)',
                   'Q847094': "en:The_Hitchhiker's_Guide_to_the_Galaxy_(TV_series)",
                   'Q999999999': None}
    assert len(calls) == 1


def test_wikipedia_articles_asks_50_items_at_a_time():
    calls = []
    qids = [f'Q{i}' for i in range(1, 121)]
    got = wikipedia_articles(qids, get=sitelinks_get(calls))
    assert [len(c) for c in calls] == [50, 50, 20]
    assert set(got) == set(qids) and all(v is None for v in got.values())


def test_wikipedia_articles_merged_item_answers_under_its_target():
    data = {'entities': {'Q114819': {**_fixture('wikidata_sitelinks.json')['entities']['Q114819'],
                                     'redirects': {'from': 'Q1', 'to': 'Q114819'}}}}
    got = wikipedia_articles(['Q1'], get=lambda *a, **k: _Response(data))
    assert got == {'Q1': 'fi:Dyyni_(vuoden_1984_elokuva)'}


def test_wikipedia_articles_error_raises():
    with pytest.raises(AdaptationReadError):
        wikipedia_articles(['Q114819'], get=sitelinks_get([], status=503))
    with pytest.raises(AdaptationReadError):
        wikipedia_articles(['Q114819'], get=sitelinks_get([], data={'error': {'code': 'maxlag'}}))


def test_wikipedia_articles_nothing_to_ask():
    assert wikipedia_articles([], get=lambda *a, **k: pytest.fail('no request')) == {}


# --- Lisää sovitus suggests the films and series among a book item's
# derivative works (P4969)


def test_wikidata_book_item_rejection_carries_label_and_derivative_works():
    """ The novella Rita Hayworth and Shawshank Redemption (a literary work):
    refused, with what Lisää sovitus needs to suggest its film. """
    with pytest.raises(NotAnAdaptation) as e:
        read_wikidata('Q968314', get=wikidata_get('Q968314'))
    assert str(e.value) == 'ei elokuva eikä sarja: Q968314'
    assert e.value.qid == 'Q968314'
    assert e.value.label == 'Rita Hayworth ja Shawshankin vankila'
    assert e.value.derived == ['Q172241']


def test_wikidata_item_without_derivative_works_has_none():
    with pytest.raises(NotAnAdaptation) as e:
        read_wikidata('Q190192', get=wikidata_get('Q190192'))
    assert (e.value.qid, e.value.label, e.value.derived) == (
        'Q190192', 'Dyyni', [])


def test_resolve_failure_has_no_item():
    with pytest.raises(NotAnAdaptation) as e:
        resolve_wikipedia('fi:Ei_tällaista_sivua_qq',
                          get=wikipedia_get('wikipedia_missing.json'))
    assert (e.value.qid, e.value.label, e.value.derived) == (None, None, [])


def derived_get(*fixtures, status=200):
    """ A stand-in for requests.get serving one batched wbgetentities read
    of the entities in the fixtures; records each request's params. """
    entities = {}
    for name in fixtures:
        entities.update(_fixture(name)['entities'])
    calls = []

    def get(url, params=None, headers=None, timeout=None):
        assert headers and 'sf-bibliografia.fi' in headers['User-Agent']
        assert timeout == 5.0
        assert url == 'https://www.wikidata.org/w/api.php'
        calls.append(params)
        asked = params['ids'].split('|')
        return _Response({'entities': {q: entities[q] for q in asked
                                       if q in entities}}, status)
    get.calls = calls
    return get


def test_read_derived_film_of_the_novella():
    get = derived_get('wikidata_derived_Q968314.json')
    assert read_derived(['Q172241'], get=get) == [
        {'qid': 'Q172241', 'label': 'Rita Hayworth – avain pakoon',
         'year': 1994, 'kind': 'elokuva'}]
    assert len(get.calls) == 1
    assert get.calls[0]['action'] == 'wbgetentities'
    assert get.calls[0]['props'] == 'labels|claims'


def test_read_derived_keeps_order_series_start_year_and_english_label():
    get = derived_get('wikidata_derived_Q190192.json')
    got = read_derived(['Q114819', 'Q987305', 'Q60834962', 'Q109228991'],
                       get=get)
    assert [(s['qid'], s['label'], s['year'], s['kind']) for s in got] == [
        ('Q114819', 'Dyyni', 1984, 'elokuva'),
        ('Q987305', "Frank Herbert's Dune", 2000, 'tv-sarja'),
        ('Q60834962', 'Dyyni', 2021, 'elokuva'),
        ('Q109228991', 'Dyyni: Osa kaksi', 2023, 'elokuva')]
    assert len(get.calls) == 1


def test_read_derived_drops_what_is_not_a_film_or_series():
    # the novella itself is a literary work
    get = derived_get('wikidata_Q968314.json', 'wikidata_derived_Q968314.json')
    got = read_derived(['Q968314', 'Q172241', 'Q404'], get=get)
    assert [s['qid'] for s in got] == ['Q172241']


def test_read_derived_missing_year_is_none():
    data = _fixture('wikidata_derived_Q968314.json')
    del data['entities']['Q172241']['claims']['P577']
    got = read_derived(['Q172241'], get=lambda *a, **k: _Response(data))
    assert got[0]['year'] is None


def test_read_derived_at_most_ten_in_one_request():
    film = _fixture('wikidata_derived_Q968314.json')['entities']['Q172241']
    qids = [f'Q{n}' for n in range(1, 61)]
    calls = []

    def get(url, params=None, headers=None, timeout=None):
        calls.append(params['ids'].split('|'))
        return _Response({'entities': {q: {**film, 'id': q}
                                       for q in calls[-1]}})
    got = read_derived(qids, get=get)
    assert [s['qid'] for s in got] == qids[:10]
    # one request; wbgetentities answers at most 50 ids
    assert len(calls) == 1 and len(calls[0]) == 50


def test_read_derived_nothing_to_ask():
    def get(*args, **kwargs):
        pytest.fail('no request')
    assert read_derived([], get=get) == []


def test_read_derived_error_raises():
    with pytest.raises(AdaptationReadError):
        read_derived(['Q172241'],
                     get=derived_get('wikidata_derived_Q968314.json',
                                     status=503))
    with pytest.raises(AdaptationReadError):
        read_derived(['Q172241'], get=lambda *a, **k: _Response(
            {'error': {'code': 'maxlag'}}))


def test_read_derived_tv_episode():
    get = derived_get('wikidata_Q142121972.json')
    assert read_derived(['Q142121972'], get=get) == [
        {'qid': 'Q142121972', 'label': 'The Accomplice', 'year': 1960,
         'kind': 'tv-jakso'}]


def test_read_derived_radio_play():
    get = derived_get('wikidata_Q24958.json')
    assert read_derived(['Q24958'], get=get) == [
        {'qid': 'Q24958', 'label': 'Maailmojen sota', 'year': 1938,
         'kind': 'kuunnelma'}]
