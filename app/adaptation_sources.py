""" Reads a film's or series' details from TMDb or Wikidata (Sovitukset).

TMDb is the main source; Wikidata is read for an adaptation without a TMDb
link, and for the Finnish title a TMDb item lacks. A Wikipedia article is
read through its Wikidata item. IMDb is never read.
Every request has a 5 s timeout and any failure raises AdaptationReadError,
whose message is stored in adaptation.error. The `get` parameter is
requests.get, replaceable in tests. Design: suomisf-ui
docs/ui-redesign/pages/sovitukset.md.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Optional

import requests

from app.adaptation_links import wikipedia_id

TIMEOUT = 5.0
USER_AGENT = {'User-Agent': 'SuomiSF-bibliografia/1.0 (https://www.sf-bibliografia.fi)'}
NOT_AN_ADAPTATION = 'ei elokuva eikä sarja'

# Wikidata classes (P31) accepted as a film or a series.
# A rejected item is checked again monthly, so adding a class here heals earlier rejections.
WIKIDATA_FILM = {
    'Q11424', 'Q202866', 'Q506240',  # film, animated film, television film
    'Q24869', 'Q29168811', 'Q24862',  # feature film, animated feature film, short film
    'Q20650540',  # anime film
}
WIKIDATA_TV = {
    'Q5398426', 'Q1259759', 'Q581714',  # television series, miniseries, animated series
    'Q526877', 'Q15416', 'Q63952888',  # web series, television program, anime television series
    'Q117467246',  # animated television series
}
# One episode of a series (kind 'ep'), e.g. Moment of Fear: The Accomplice, based on Conjure Wife.
WIKIDATA_EPISODE = {
    'Q21191270', 'Q21664088',  # television series episode, two-part episode
}
# A radio play (kind 'rad'): one play (The War of the Worlds 1938) or a series of them (Hitchhiker's Guide 1978).
WIKIDATA_RADIO = {
    'Q2635894', 'Q3511312',  # radio drama, radio drama series
}

Get = Callable[..., Any]


@dataclass
class AdaptationData:
    """ What a source says about a film, a series, one episode of a series or a radio play. """
    kind: Literal['film', 'tv', 'ep', 'rad']
    orig_title: str
    title_fi: Optional[str]
    year_start: Optional[int]
    year_end: Optional[int]
    running: bool
    directors: list[str] = field(default_factory=list)
    channels: list[str] = field(default_factory=list)
    # an episode's series (Wikidata P179)
    series: Optional[str] = None
    imdb_id: Optional[str] = None
    # 'movie/841' or 'tv/1399' (Wikidata P4947 / P4983): joins a Wikidata line to the work's TMDb line
    tmdb_id: Optional[str] = None
    # other sites' ids shown as links on the line: {'elonet': '115493', 'archive': 'lost_world'}
    ext_ids: dict[str, str] = field(default_factory=dict)


class AdaptationReadError(Exception):
    """ The source could not be read (network, HTTP error, unexpected data). """


class NotAnAdaptation(AdaptationReadError):
    """ The Wikidata item is not a film or a series (e.g. the book itself).

    qid and label (fi, else en) name the item, None when no item was read;
    derived lists its derivative works (P4969), the ids Lisää sovitus
    reads its suggestions from (read_derived).
    """

    def __init__(self, message: str, qid: Optional[str] = None,
                 label: Optional[str] = None,
                 derived: Optional[list[str]] = None) -> None:
        super().__init__(message)
        self.qid = qid
        self.label = label
        self.derived = derived or []


def _json(get: Get, url: str, params: Optional[dict] = None, timeout: float = TIMEOUT) -> Any:
    try:
        r = get(url, params=params, headers=USER_AGENT, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except (requests.RequestException, ValueError) as exp:
        raise AdaptationReadError(f'{url}: {exp}') from exp


def _finnish(title_fi: Optional[str], orig: str) -> Optional[str]:
    """ A Finnish title only when there is one and it differs from the original. """
    title_fi = (title_fi or '').strip()
    return title_fi if title_fi and title_fi != orig else None


def _values(claims: dict, prop: str) -> list:
    return [c['mainsnak']['datavalue']['value'] for c in claims.get(prop, [])
            if c.get('mainsnak', {}).get('datavalue')]


def _year(time_value: dict) -> Optional[int]:
    """ The year of a Wikidata time value such as +1984-12-14T00:00:00Z. """
    try:
        return int(time_value['time'][1:5])
    except (KeyError, ValueError, TypeError):
        return None


def _label(labels: dict) -> Optional[str]:
    for lang in ('fi', 'en'):
        if lang in labels:
            return labels[lang]['value']
    return next(iter(labels.values()), {}).get('value')


def _entity(qid: str, get: Get, timeout: float) -> dict:
    data = _json(get, f'https://www.wikidata.org/wiki/Special:EntityData/{qid}.json', timeout=timeout)
    entities = data.get('entities') if isinstance(data, dict) else None
    if not entities:
        raise AdaptationReadError(f'{qid}: no entity in the response')
    # a merged item answers under the item it was merged into
    return entities.get(qid) or next(iter(entities.values()))


def _labels_of(ids: list[str], get: Get, timeout: float) -> dict[str, str]:
    if not ids:
        return {}
    data = _json(get, 'https://www.wikidata.org/w/api.php', {
        'action': 'wbgetentities', 'ids': '|'.join(ids), 'props': 'labels',
        'languages': 'fi|en', 'format': 'json'}, timeout)
    return {i: _label(e.get('labels', {})) or i for i, e in data.get('entities', {}).items()}


def _is_free(doc: dict) -> bool:
    """ Public domain or Creative Commons, or in IA's curated feature_films collection
    (public-domain classics there often have no licence field: Frankenstein 1910). """
    licence = doc.get('licenseurl') if isinstance(doc.get('licenseurl'), str) else ''
    collections = doc.get('collection') or []
    collections = [collections] if isinstance(collections, str) else collections
    return 'publicdomain' in licence or 'creativecommons' in licence or 'feature_films' in collections


def choose_archive_item(ids: list[str], *, timeout: float = TIMEOUT, get: Get = requests.get) -> Optional[str]:
    """ The one Internet Archive copy to link: free (see _is_free), licensed copies first,
    then the most downloads. Ids that no longer exist drop out (the search only finds
    existing items). None when no copy is free or IA does not answer; never raises. """
    ids = [i for i in ids if re.fullmatch(r'[A-Za-z0-9._-]+', i or '')]
    if not ids:
        return None
    try:
        r = get('https://archive.org/advancedsearch.php', headers=USER_AGENT, timeout=timeout, params={
            'q': f"identifier:({' OR '.join(ids)})", 'fl[]': ['identifier', 'licenseurl', 'downloads', 'collection'],
            'rows': len(ids), 'output': 'json'})
        r.raise_for_status()
        docs = [d for d in r.json()['response']['docs'] if isinstance(d, dict) and d.get('identifier') in ids]
        free = [d for d in docs if _is_free(d)]
        if not free:
            return None

        def downloads(d: dict) -> int:
            try:
                return int(d.get('downloads') or 0)
            except (TypeError, ValueError):
                return 0
        best = max(free, key=lambda d: (isinstance(d.get('licenseurl'), str) and bool(d.get('licenseurl')),
                                         downloads(d)))
        return str(best['identifier'])
    except Exception:  # pylint: disable=broad-except
        # an odd answer must not stop the adaptation being added; it just has no IA link
        return None


def read_wikidata(qid: str, *, timeout: float = TIMEOUT, get: Get = requests.get,
                  archive: Optional[Callable[[list[str]], Optional[str]]] = None) -> AdaptationData:
    """ A Wikidata film or series item; NotAnAdaptation for anything else.
    `archive` picks the Internet Archive copy among the item's ids (choose_archive_item). """
    entity = _entity(qid, get, timeout)
    claims = entity.get('claims', {})
    kind = _kind(claims)
    if kind is None:
        raise NotAnAdaptation(
            f'{NOT_AN_ADAPTATION}: {qid}', qid=qid,
            label=_label(entity.get('labels', {})),
            derived=[v['id'] for v in _values(claims, 'P4969')])
    labels = entity.get('labels', {})
    titles = _values(claims, 'P1476')
    orig = (titles[0]['text'] if titles else None) or (labels.get('en') or {}).get('value') or _label(labels) or qid
    director_ids = [v['id'] for v in _values(claims, 'P57')]
    channel_ids = [v['id'] for v in _values(claims, 'P449')]
    if kind == 'rad' and not channel_ids:
        # a radio play often names its distributor instead (War of the Worlds 1938: CBS Radio)
        channel_ids = [v['id'] for v in _values(claims, 'P750')]
    series_ids = [v['id'] for v in _values(claims, 'P179')][:1] if kind in ('ep', 'rad') else []
    names = _labels_of(director_ids + channel_ids + series_ids, get, timeout)
    if kind in ('film', 'ep'):
        years = [y for y in (_year(v) for v in _values(claims, 'P577')) if y]
        start, end, running = (min(years) if years else None), None, False
    elif kind == 'rad':
        # first broadcast (P1191 date of first performance), else publication or start; an end only when
        # given: Wikidata seldom has one, and a missing end does not mean still on air
        firsts = [y for p in ('P1191', 'P577', 'P580') for y in (_year(v) for v in _values(claims, p)) if y]
        ends = [y for y in (_year(v) for v in _values(claims, 'P582')) if y]
        start = min(firsts) if firsts else None
        end, running = (max(ends) if ends else None), False
    else:
        starts = [y for y in (_year(v) for v in _values(claims, 'P580')) if y]
        ends = [y for y in (_year(v) for v in _values(claims, 'P582')) if y]
        start = min(starts) if starts else None
        end = max(ends) if ends else None
        running = start is not None and end is None
    imdb = _values(claims, 'P345')
    tmdb_movie, tmdb_tv = _values(claims, 'P4947'), _values(claims, 'P4983')
    # an item may carry both ids (a series also listed as a TMDb movie):
    # the id of the item's own kind wins
    by_kind = [('movie', tmdb_movie), ('tv', tmdb_tv)]
    if kind == 'tv':
        by_kind.reverse()
    # an episode's TV id would be its series': the line would join the whole series
    tmdb_id = None if kind in ('ep', 'rad') else next((f'{path}/{ids[0]}' for path, ids in by_kind if ids), None)
    # '_v': read by the reader that collects these ids (migration 056); older rows are re-read once
    ext_ids: dict[str, str] = {'_v': '1'}
    elonet = _values(claims, 'P2346')
    if elonet:
        ext_ids['elonet'] = str(elonet[0])
    archive_ids = [str(v) for v in _values(claims, 'P724')]
    if archive_ids:
        # every copy joins the line (an admin may link another copy than the one chosen)
        ext_ids['archive_ids'] = ' '.join(archive_ids)
        chosen = (archive or (lambda ids: choose_archive_item(ids, timeout=timeout)))(archive_ids)
        if chosen:
            ext_ids['archive'] = chosen
    # the article Lisää sovitus links instead of the item: Finnish, else English
    article = _article(entity)
    if article:
        ext_ids['wikipedia'] = article
    return AdaptationData(
        kind=kind, orig_title=orig, title_fi=_finnish((labels.get('fi') or {}).get('value'), orig),
        year_start=start, year_end=end, running=running,
        directors=[names[i] for i in director_ids if i in names],
        channels=[names[i] for i in channel_ids if i in names],
        series=next((names[i] for i in series_ids if i in names), None),
        imdb_id=imdb[0] if imdb else None, tmdb_id=tmdb_id, ext_ids=ext_ids)


def _kind(claims: dict) -> Optional[Literal['film', 'tv', 'ep', 'rad']]:
    classes = {v['id'] for v in _values(claims, 'P31')}
    if classes & WIKIDATA_RADIO:
        return 'rad'
    if classes & WIKIDATA_EPISODE:
        return 'ep'
    if classes & WIKIDATA_FILM:
        return 'film'
    if classes & WIKIDATA_TV:
        return 'tv'
    return None


MAX_SUGGESTIONS = 10
SUGGESTION_KINDS = {'film': 'elokuva', 'tv': 'tv-sarja', 'ep': 'tv-jakso', 'rad': 'kuunnelma'}


def read_derived(qids: list[str], *, timeout: float = TIMEOUT,
                 get: Get = requests.get) -> list[dict]:
    """ The films and series among a book item's derivative works, in the
    item's order, at most MAX_SUGGESTIONS: {qid, label (fi, else en),
    year (a film's first publication, a series' start), kind ('elokuva' or
    'tv-sarja')}. One wbgetentities request for at most 50 ids, never one
    per item; AdaptationReadError when it fails. """
    if not qids:
        return []
    data = _json(get, 'https://www.wikidata.org/w/api.php', {
        'action': 'wbgetentities', 'ids': '|'.join(qids[:SITELINKS_BATCH]),
        'props': 'labels|claims', 'languages': 'fi|en',
        'format': 'json'}, timeout)
    if not isinstance(data, dict) or 'error' in data:
        raise AdaptationReadError(f'wbgetentities: {data!r:.200}')
    entities = data.get('entities') or {}
    found = []
    for qid in qids[:SITELINKS_BATCH]:
        entity = entities.get(qid) or {}
        claims = entity.get('claims', {})
        kind = _kind(claims)
        if kind is None:
            continue
        dates = _values(claims, {'tv': 'P580', 'rad': 'P1191'}.get(kind, 'P577')) \
            or _values(claims, 'P577')
        years = [y for y in (_year(v) for v in dates) if y]
        found.append({'qid': qid,
                      'label': _label(entity.get('labels', {})) or qid,
                      'year': min(years) if years else None,
                      'kind': SUGGESTION_KINDS[kind]})
        if len(found) == MAX_SUGGESTIONS:
            break
    return found


def _article(entity: dict) -> Optional[str]:
    """ The item's Finnish, else English, Wikipedia article as 'fi:Title', or None. """
    for lang in ('fi', 'en'):
        title = (entity.get('sitelinks', {}).get(f'{lang}wiki') or {}).get('title')
        article = wikipedia_id(lang, title) if title else None
        if article:
            return article
    return None


SITELINKS_BATCH = 50  # wbgetentities' limit for anonymous clients


def wikipedia_articles(qids: list[str], *, timeout: float = TIMEOUT,
                       get: Get = requests.get) -> dict[str, Optional[str]]:
    """ The fi, else en, article of each item (None: no article, or no such item). Only the sitelinks,
    50 items per request: the conversion script's lookup, not a full read_wikidata per item. """
    result: dict[str, Optional[str]] = {}
    for i in range(0, len(qids), SITELINKS_BATCH):
        chunk = qids[i:i + SITELINKS_BATCH]
        data = _json(get, 'https://www.wikidata.org/w/api.php', {
            'action': 'wbgetentities', 'ids': '|'.join(chunk), 'props': 'sitelinks',
            'sitefilter': 'fiwiki|enwiki', 'format': 'json'}, timeout)
        if not isinstance(data, dict) or 'error' in data:
            raise AdaptationReadError(f'wbgetentities: {(data or {}).get("error") if isinstance(data, dict) else data}')
        entities = data.get('entities') or {}
        # a merged item answers under the item it was merged into
        by_asked = {(e.get('redirects') or {}).get('from') or key: e for key, e in entities.items()}
        for qid in chunk:
            result[qid] = _article(by_asked.get(qid) or {})
    return result


def resolve_wikipedia(source_id: str, *, timeout: float = TIMEOUT, get: Get = requests.get) -> str:
    """ The Wikidata item of a Wikipedia article ('fi:Dyyni_(romaani)'), redirects followed.
    NotAnAdaptation when the page does not exist or has no item. """
    lang, _, title = source_id.partition(':')
    # the host comes from the id: only the two wikis Sovitukset links, whatever the caller passes
    if lang not in ('fi', 'en') or not title:
        raise NotAnAdaptation(f'{NOT_AN_ADAPTATION}: {source_id} ei ole suomen- tai englanninkielinen Wikipedia-sivu')
    data = _json(get, f'https://{lang}.wikipedia.org/w/api.php', {
        'action': 'query', 'prop': 'pageprops', 'ppprop': 'wikibase_item', 'redirects': '1',
        'titles': title, 'format': 'json', 'formatversion': '2'}, timeout)
    try:
        pages = data['query']['pages']
    except (KeyError, TypeError) as exp:
        raise AdaptationReadError(f'{source_id}: unexpected answer') from exp
    qid = next((p.get('pageprops', {}).get('wikibase_item') for p in pages if isinstance(p, dict)), None)
    if not qid or not re.fullmatch(r'Q\d+', qid):
        raise NotAnAdaptation(f'{NOT_AN_ADAPTATION}: Wikipedia-sivua {source_id} ei löydy Wikidatasta')
    return qid


def read_wikipedia(source_id: str, *, timeout: float = TIMEOUT, get: Get = requests.get,
                   archive: Optional[Callable[[list[str]], Optional[str]]] = None) -> AdaptationData:
    """ The film or series a Wikipedia article is about, read from its Wikidata item;
    NotAnAdaptation for anything else (the book's own article). """
    qid = resolve_wikipedia(source_id, timeout=timeout, get=get)
    data = read_wikidata(qid, timeout=timeout, get=get, archive=archive)
    data.ext_ids['wikidata'] = qid
    return data


def wikidata_fi_label(qid: str, *, timeout: float = TIMEOUT, get: Get = requests.get) -> Optional[str]:
    """ The item's Finnish label, or None. """
    return ((_entity(qid, get, timeout).get('labels', {}).get('fi')) or {}).get('value')


TMDB_RUNNING = {'Returning Series', 'In Production', 'Planned'}
TMDB_APPEND = {'movie': 'credits,external_ids,translations,alternative_titles',
               'tv': 'external_ids,translations,alternative_titles'}


def _tmdb_year(date: Optional[str]) -> Optional[int]:
    try:
        return int((date or '')[:4]) or None
    except ValueError:
        return None


def read_tmdb(source_id: str, *, api_key: str, timeout: float = TIMEOUT, get: Get = requests.get) -> AdaptationData:
    """ A TMDb movie or series ('movie/841', 'tv/1399').

    api_key is TMDb's API read access token, sent as a bearer header: never in
    the address, so never in an error message or a log. Without one nothing
    is requested.
    """
    if not api_key:
        raise AdaptationReadError('TMDB_API_KEY puuttuu')
    kind_path = source_id.split('/', 1)[0]
    if kind_path not in TMDB_APPEND:
        raise AdaptationReadError(f'tuntematon TMDb-tunniste: {source_id}')
    url = f'https://api.themoviedb.org/3/{source_id}'
    try:
        r = get(url, params={'append_to_response': TMDB_APPEND[kind_path]}, timeout=timeout,
                headers={**USER_AGENT, 'Authorization': f'Bearer {api_key}', 'Accept': 'application/json'})
        r.raise_for_status()
        data = r.json()
    except (requests.RequestException, ValueError) as exp:
        raise AdaptationReadError(f'{url}: {exp}') from exp
    film = kind_path == 'movie'
    orig = (data.get('original_title') if film else data.get('original_name')) \
        or data.get('title') or data.get('name') or source_id
    fi = next((t.get('data', {}) for t in data.get('translations', {}).get('translations', [])
               if t.get('iso_639_1') == 'fi'), {})
    alt = data.get('alternative_titles', {})
    alt_fi = next((a.get('title') for a in alt.get('titles', alt.get('results', []))
                   if a.get('iso_3166_1') == 'FI'), None)
    title_fi = _finnish(fi.get('title' if film else 'name') or alt_fi, orig)
    if film:
        start, end, running = _tmdb_year(data.get('release_date')), None, False
        directors = [c['name'] for c in data.get('credits', {}).get('crew', []) if c.get('job') == 'Director']
        channels: list[str] = []
    else:
        running = data.get('status') in TMDB_RUNNING
        start = _tmdb_year(data.get('first_air_date'))
        end = None if running else _tmdb_year(data.get('last_air_date'))
        directors = []
        channels = [n['name'] for n in data.get('networks', []) if n.get('name')]
    return AdaptationData(
        kind='film' if film else 'tv', orig_title=orig, title_fi=title_fi, year_start=start,
        year_end=end, running=running, directors=directors, channels=channels,
        imdb_id=(data.get('external_ids') or {}).get('imdb_id') or None, tmdb_id=source_id)
