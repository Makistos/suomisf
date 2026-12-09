#!/usr/bin/env python3
""" Saves the TMDb and Wikidata responses the adaptation reader tests use.

Run by hand when a fixture needs refreshing:
    pdm run python scripts/capture_adaptation_fixtures.py
(--sitelinks, --derived or --tmdb: only those fixtures).
Wikidata needs no key. TMDb items are skipped unless TMDB_API_KEY (TMDb's
API read access token) is set in the environment or .env. Wikidata entities are trimmed to the labels
and statements the reader uses, so the fixtures stay small.
"""

import json
import os
import sys

import requests
from dotenv import dotenv_values

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   'tests', 'fixtures', 'adaptations')
UA = {'User-Agent': 'SuomiSF-bibliografia/1.0 (https://www.sf-bibliografia.fi)'}
WIKIDATA_ITEMS = ['Q114819', 'Q23572', 'Q190192', 'Q847094', 'Q477516', 'Q721737',
                  'Q142121972',  # a TV episode (Moment of Fear: The Accomplice)
                  'Q24958', 'Q3521267']  # radio plays: War of the Worlds 1938, Hitchhiker's Guide 1978
# Dune 1984, Game of Thrones, the Dune novel, Hitchhiker's Guide 1981
# (TV with TMDb movie and TV ids), Watership Down 1999 (animated
# television series class)
# P4947 / P4983: the TMDb movie / series id, to join a Wikidata line to the work's TMDb line
WIKIDATA_PROPS = ['P31', 'P57', 'P577', 'P449', 'P580', 'P582', 'P345', 'P1476', 'P4947', 'P4983',
                  'P2346', 'P724',  # Elonet, Internet Archive
                  # derivative works: Lisää sovitus suggests a book's films
                  'P4969',
                  'P179',  # an episode's series
                  'P1191', 'P750']  # a radio play's first broadcast and distributor
# --derived: a book item and the batched read of its derivative works
# (the novella Rita Hayworth and Shawshank Redemption -> The Shawshank
# Redemption; the Dune novel's films, series and others, for the filter)
DERIVED_ITEMS = {'Q968314': True, 'Q190192': False}  # True: save the item too
DERIVED_PROPS = ['P31', 'P577', 'P580']
# Wikipedia page -> Wikidata item lookups (Sovitukset Wikipedia links): file name -> (language, title)
WIKIPEDIA_PAGES = {
    'wikipedia_fi_film.json': ('fi', None),          # Dune 1984's own fi article, from its sitelinks
    'wikipedia_en_only.json': ('en', None),          # Hitchhiker's Guide 1981: en article only
    'wikipedia_redirect.json': ('en', 'Game of thrones'),
    'wikipedia_missing.json': ('fi', 'Ei tällaista sivua qq'),
    'wikipedia_fi_book.json': ('fi', None),          # the Dune novel's fi article
}
WIKIPEDIA_FROM_ITEM = {'wikipedia_fi_film.json': ('Q114819', 'fiwiki'),
                       'wikipedia_en_only.json': ('Q847094', 'enwiki'),
                       'wikipedia_fi_book.json': ('Q190192', 'fiwiki')}
# Dune 1984, Dune: Part Two, Game of Thrones, House of the Dragon, Frank Herbert's Dune
# fi article, en-only, a book item, a missing item: the batched sitelinks lookup (wikipedia_articles)
SITELINK_ITEMS = ['Q114819', 'Q847094', 'Q190192', 'Q999999999']
TMDB_ITEMS = ['movie/841', 'movie/693134', 'tv/1399', 'tv/94997', 'tv/19566']
TMDB_APPEND = {'movie': 'credits,external_ids,translations,alternative_titles',
               'tv': 'external_ids,translations,alternative_titles'}


def save(name: str, data) -> None:
    with open(os.path.join(OUT, name), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print('saved', name)


def trim_entity(entity: dict) -> dict:
    return {
        'id': entity['id'],
        'labels': {k: v for k, v in entity.get('labels', {}).items() if k in ('fi', 'en')},
        'claims': {p: entity['claims'][p] for p in WIKIDATA_PROPS if p in entity.get('claims', {})},
        # the article Lisää sovitus links: fi first, else en
        'sitelinks': {k: {f: v[f] for f in ('site', 'title', 'url') if f in v}
                      for k, v in entity.get('sitelinks', {}).items() if k in ('fiwiki', 'enwiki')},
    }


def capture_wikidata(qid: str) -> None:
    r = requests.get(f'https://www.wikidata.org/wiki/Special:EntityData/{qid}.json', headers=UA, timeout=20)
    r.raise_for_status()
    entity = trim_entity(r.json()['entities'][qid])
    save(f'wikidata_{qid}.json', {'entities': {qid: entity}})
    ids = sorted({c['mainsnak']['datavalue']['value']['id']
                  for p in ('P57', 'P449', 'P179', 'P750') for c in entity['claims'].get(p, [])
                  if c['mainsnak'].get('datavalue')})
    if ids:
        r = requests.get('https://www.wikidata.org/w/api.php', headers=UA, timeout=20, params={
            'action': 'wbgetentities', 'ids': '|'.join(ids), 'props': 'labels',
            'languages': 'fi|en', 'format': 'json'})
        r.raise_for_status()
        save(f'wikidata_labels_{qid}.json', r.json())


def capture_derived(qid: str, save_item: bool) -> None:
    r = requests.get('https://www.wikidata.org/wiki/Special:EntityData/'
                     f'{qid}.json', headers=UA, timeout=20)
    r.raise_for_status()
    entity = trim_entity(r.json()['entities'][qid])
    if save_item:
        save(f'wikidata_{qid}.json', {'entities': {qid: entity}})
    ids = [c['mainsnak']['datavalue']['value']['id']
           for c in entity['claims'].get('P4969', [])
           if c['mainsnak'].get('datavalue')]
    r = requests.get('https://www.wikidata.org/w/api.php', headers=UA,
                     timeout=20, params={
                         'action': 'wbgetentities', 'ids': '|'.join(ids),
                         'props': 'labels|claims', 'languages': 'fi|en',
                         'format': 'json'})
    r.raise_for_status()
    # the main values only: qualifiers and references make it large
    entities = {k: {'id': e['id'], 'labels': e.get('labels', {}),
                    'claims': {p: [{'mainsnak': c['mainsnak'],
                                    'rank': c.get('rank')}
                                   for c in e['claims'][p]]
                               for p in DERIVED_PROPS
                               if p in e.get('claims', {})}}
                for k, e in r.json()['entities'].items()}
    save(f'wikidata_derived_{qid}.json', {'entities': entities})


def capture_wikipedia(name: str, lang: str, title: str) -> None:
    r = requests.get(f'https://{lang}.wikipedia.org/w/api.php', headers=UA, timeout=20, params={
        'action': 'query', 'prop': 'pageprops', 'ppprop': 'wikibase_item', 'redirects': '1',
        'titles': title, 'format': 'json', 'formatversion': '2'})
    r.raise_for_status()
    save(name, r.json())


def capture_sitelinks() -> None:
    r = requests.get('https://www.wikidata.org/w/api.php', headers=UA, timeout=20, params={
        'action': 'wbgetentities', 'ids': '|'.join(SITELINK_ITEMS), 'props': 'sitelinks',
        'sitefilter': 'fiwiki|enwiki', 'format': 'json'})
    r.raise_for_status()
    save('wikidata_sitelinks.json', r.json())


def trim_tmdb(data: dict) -> dict:
    """ The fields the reader uses: titles, dates, status, networks, the IMDb id,
    the Finnish translation and Finnish alternative titles, the directors. """
    keep = {k: data[k] for k in ('id', 'title', 'name', 'original_title', 'original_name', 'release_date',
                                 'first_air_date', 'last_air_date', 'status', 'in_production') if k in data}
    keep['networks'] = [{'name': n['name']} for n in data.get('networks', [])]
    keep['external_ids'] = {'imdb_id': data.get('external_ids', {}).get('imdb_id')}
    keep['translations'] = {'translations': [t for t in data.get('translations', {}).get('translations', [])
                                             if t.get('iso_639_1') == 'fi']}
    alt = data.get('alternative_titles', {})
    key = 'titles' if 'titles' in alt else 'results'
    keep['alternative_titles'] = {key: [a for a in alt.get(key, []) if a.get('iso_3166_1') == 'FI']}
    if 'credits' in data:
        keep['credits'] = {'crew': [{'job': c['job'], 'name': c['name']} for c in data['credits'].get('crew', [])
                                    if c.get('job') == 'Director']}
    return keep


def capture_tmdb(source_id: str, key: str) -> None:
    kind = source_id.split('/')[0]
    # the read access token as a bearer header: never in the address, so never in an error or a log
    r = requests.get(f'https://api.themoviedb.org/3/{source_id}', timeout=20,
                     headers={'Authorization': f'Bearer {key}', 'Accept': 'application/json'},
                     params={'append_to_response': TMDB_APPEND[kind]})
    r.raise_for_status()
    save(f"tmdb_{source_id.replace('/', '_')}.json", trim_tmdb(r.json()))


def main() -> int:
    if '--sitelinks' in sys.argv:
        capture_sitelinks()
        return 0
    if '--derived' in sys.argv:
        for qid, save_item in DERIVED_ITEMS.items():
            capture_derived(qid, save_item)
        return 0
    only_tmdb = '--tmdb' in sys.argv
    for qid in [] if only_tmdb else WIKIDATA_ITEMS:
        capture_wikidata(qid)
    for name, (lang, title) in ({} if only_tmdb else WIKIPEDIA_PAGES).items():
        if title is None:
            qid, site = WIKIPEDIA_FROM_ITEM[name]
            with open(os.path.join(OUT, f'wikidata_{qid}.json'), encoding='utf-8') as f:
                title = json.load(f)['entities'][qid]['sitelinks'][site]['title']
        capture_wikipedia(name, lang, title)
    key = os.environ.get('TMDB_API_KEY') or dotenv_values().get('TMDB_API_KEY')
    if not key:
        print('TMDB_API_KEY not set: TMDb fixtures skipped')
        return 0
    for source_id in TMDB_ITEMS:
        capture_tmdb(source_id, key)
    return 0


if __name__ == '__main__':
    sys.exit(main())
