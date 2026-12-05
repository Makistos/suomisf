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
                                    read_tmdb, read_wikidata, wikidata_fi_label)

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


@pytest.mark.network
def test_live_wikidata():
    assert read_wikidata('Q114819').year_start == 1984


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
