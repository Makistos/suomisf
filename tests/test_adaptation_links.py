"""Recognising adaptation links (Sovitukset) among a work's links.

Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.
"""

import json
from pathlib import Path

import pytest

from app.adaptation_links import canonical_url, parse_adaptation_link

# shared with suomisf-ui (src/features/adaptations/utils/__fixtures__/):
# both sides must give the same address
_VECTORS_FILE = (Path(__file__).parent / 'fixtures' / 'adaptations'
                 / 'wikipedia_canonical_vectors.json')
WIKIPEDIA_VECTORS = json.loads(_VECTORS_FILE.read_text(encoding='utf-8'))


@pytest.mark.parametrize('url, expected', [
    ('https://www.themoviedb.org/movie/438631-dune',
     {'source': 'tmdb', 'source_id': 'movie/438631'}),
    ('https://www.themoviedb.org/movie/438631-dune?language=fi',
     {'source': 'tmdb', 'source_id': 'movie/438631'}),
    ('themoviedb.org/tv/1399/',
     {'source': 'tmdb', 'source_id': 'tv/1399'}),
    ('https://www.wikidata.org/wiki/Q63985561',
     {'source': 'wikidata', 'source_id': 'Q63985561'}),
    ('http://www.wikidata.org/entity/Q63985561',
     {'source': 'wikidata', 'source_id': 'Q63985561'}),
    ('https://www.imdb.com/title/tt0087182/',
     {'source': 'imdb', 'source_id': 'tt0087182'}),
    ('https://m.imdb.com/title/tt0087182/?ref_=nv_sr',
     {'source': 'imdb', 'source_id': 'tt0087182'}),
    ('https://www.imdb.com/fi/title/tt0087182',
     {'source': 'imdb', 'source_id': 'tt0087182'}),
    ('https://elonet.finna.fi/Record/kavi.elonet_elokuva_115493',
     {'source': 'elonet', 'source_id': '115493'}),
    ('elonet.finna.fi/Record/kavi.elonet_elokuva_115493/',
     {'source': 'elonet', 'source_id': '115493'}),
    ('https://archive.org/details/lost_world',
     {'source': 'archive', 'source_id': 'lost_world'}),
    ('http://www.archive.org/details/lost_world/',
     {'source': 'archive', 'source_id': 'lost_world'}),
])
def test_recognised(url, expected):
    assert parse_adaptation_link(url) == expected


@pytest.mark.parametrize('url', [
    'https://www.imdb.com/name/nm0000186/',
    'https://www.themoviedb.org/person/137427',
    'https://www.kirjasampo.fi/fi/kulsa/x',
    'https://elonet.finna.fi/Record/kavi.elonet_henkilo_1',
    'https://archive.org/search?query=x',
    '',
    'not a url',
])
def test_ignored(url):
    assert parse_adaptation_link(url) is None


@pytest.mark.parametrize('vector', WIKIPEDIA_VECTORS,
                         ids=[v['url'] for v in WIKIPEDIA_VECTORS])
def test_wikipedia_vectors(vector):
    parsed = parse_adaptation_link(vector['url'])
    if vector['source_id'] is None:
        assert parsed is None
    else:
        assert parsed == {'source': 'wikipedia',
                          'source_id': vector['source_id']}
        assert canonical_url(parsed) == vector['canonical']


def test_canonical_elonet_and_archive():
    assert canonical_url({'source': 'elonet', 'source_id': '115493'}) == \
        'https://elonet.finna.fi/Record/kavi.elonet_elokuva_115493'
    assert canonical_url({'source': 'archive', 'source_id': 'lost_world'}) == \
        'https://archive.org/details/lost_world'


def test_adaptation_table_is_in_the_suomisf_schema():
    # without it, the unqualified name follows the search path ('public, suomisf' on the server): a backend
    # started before migration 055 had create_all() make a second, empty table in public, which the app then used
    from sqlalchemy import select
    from app.orm_decl import Adaptation
    assert Adaptation.__table__.schema == 'suomisf'
    assert 'suomisf.adaptation' in str(select(Adaptation.id))
