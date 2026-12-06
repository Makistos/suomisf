""" Recognises adaptation links (Sovitukset) among a work's links.

A TMDb movie or series page, a Wikidata item, an IMDb title page, an
Elonet film, an Internet Archive item or a Finnish or English Wikipedia
article; the id comes from the path, so slugs, query strings, fragments,
language prefixes and mobile hosts don't matter. A Wikipedia link is
recognised here by its shape only: it is an adaptation link only when a
film or series row was stored for it (impl_adaptations). Design: suomisf-ui
docs/ui-redesign/pages/sovitukset.md.
"""

import re
from typing import Literal, Optional, TypedDict
from urllib.parse import quote, unquote, urlparse


class ParsedLink(TypedDict):
    """ The source and its own id: movie/603, tv/1399, Q123, tt0087182,
    115493 (Elonet), lost_world (Internet Archive),
    fi:Dyyni_(elokuva,_1984) (Wikipedia). """
    source: Literal['tmdb', 'wikidata', 'imdb', 'elonet', 'archive',
                    'wikipedia']
    source_id: str


_TMDB = re.compile(r'^/(movie|tv)/(\d+)(?:-[^/]*)?/?$')
_WIKIDATA = re.compile(r'^/(?:wiki|entity)/(Q\d+)/?$')
# An optional language prefix such as /fi/ before /title/.
_IMDB = re.compile(r'^(?:/[a-z]{2})?/title/(tt\d+)/?$')
_ELONET = re.compile(r'^/Record/kavi\.elonet_elokuva_(\d+)/?$')
_ARCHIVE = re.compile(r'^/details/([A-Za-z0-9._-]+)/?$')
_WIKIPEDIA_HOST = re.compile(r'^(fi|en)\.(?:m\.)?wikipedia\.org$')
# MediaWiki's wfUrlencode leaves these as they are: the address Wikipedia
# itself gives (and suomisf-ui builds)
_WIKIPEDIA_SAFE = ";@$!*(),/~:"


def wikipedia_id(lang: str, title: str) -> Optional[str]:
    """ 'fi:Dyyni_(romaani)' from a language and a title as MediaWiki stores
    it: spaces as underscores, no repeated or outer underscores, the first
    letter in upper case (fi and en are case-sensitive after it only). None
    for an empty title. """
    title = re.sub(r'[ _]+', '_', title).strip('_')
    return f'{lang}:{title[:1].upper()}{title[1:]}' if title else None


def _host_is(host: str, domain: str) -> bool:
    return host == domain or host.endswith('.' + domain)


def parse_adaptation_link(url: str) -> Optional[ParsedLink]:
    """ The adaptation source a link points to, or None for any other link. """
    url = (url or '').strip()
    if not url:
        return None
    if '://' not in url:
        url = 'https://' + url
    parts = urlparse(url)
    host = (parts.hostname or '').lower()
    path = parts.path
    if _host_is(host, 'themoviedb.org'):
        m = _TMDB.match(path)
        if m:
            return {'source': 'tmdb', 'source_id': f'{m[1]}/{m[2]}'}
    elif _host_is(host, 'wikidata.org'):
        m = _WIKIDATA.match(path)
        if m:
            return {'source': 'wikidata', 'source_id': m[1]}
    elif _host_is(host, 'imdb.com'):
        m = _IMDB.match(path)
        if m:
            return {'source': 'imdb', 'source_id': m[1]}
    elif _host_is(host, 'elonet.finna.fi'):
        m = _ELONET.match(path)
        if m:
            return {'source': 'elonet', 'source_id': m[1]}
    elif _WIKIPEDIA_HOST.match(host) and path.startswith('/wiki/'):
        sid = wikipedia_id(host.split('.', 1)[0],
                           unquote(path[len('/wiki/'):]))
        if sid:
            return {'source': 'wikipedia', 'source_id': sid}
    elif _host_is(host, 'archive.org'):
        m = _ARCHIVE.match(path)
        if m:
            return {'source': 'archive', 'source_id': m[1]}
    return None


def canonical_url(link: ParsedLink) -> str:
    """ The source's own address for the item: a link without a scheme, a slug or a
    query string becomes a working link, and variants of one item one link. """
    sid = link['source_id']
    if link['source'] == 'tmdb':
        return f'https://www.themoviedb.org/{sid}'
    if link['source'] == 'wikidata':
        return f'https://www.wikidata.org/wiki/{sid}'
    if link['source'] == 'elonet':
        return f'https://elonet.finna.fi/Record/kavi.elonet_elokuva_{sid}'
    if link['source'] == 'archive':
        return f'https://archive.org/details/{sid}'
    if link['source'] == 'wikipedia':
        lang, title = sid.split(':', 1)
        encoded = quote(title, safe=_WIKIPEDIA_SAFE)
        return f'https://{lang}.wikipedia.org/wiki/{encoded}'
    return f'https://www.imdb.com/title/{sid}/'
