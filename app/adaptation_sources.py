""" Reads a film's or series' details from TMDb or Wikidata (Sovitukset).

TMDb is the main source; Wikidata is read for an adaptation without a TMDb
link, and for the Finnish title a TMDb item lacks. IMDb is never read.
Every request has a 5 s timeout and any failure raises AdaptationReadError,
whose message is stored in adaptation.error. The `get` parameter is
requests.get, replaceable in tests. Design: suomisf-ui
docs/ui-redesign/pages/sovitukset.md.
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Optional

import requests

TIMEOUT = 5.0
USER_AGENT = {'User-Agent': 'SuomiSF-bibliografia/1.0 (https://www.sf-bibliografia.fi)'}
NOT_AN_ADAPTATION = 'ei elokuva eikä sarja'

# Wikidata classes (P31) accepted as a film or a series.
# A rejected item is checked again monthly, so adding a class here heals earlier rejections.
WIKIDATA_FILM = {
    'Q11424', 'Q202866', 'Q506240',  # film, animated film, television film
    'Q24869', 'Q29168811', 'Q24862',  # feature film, animated feature film, short film
}
WIKIDATA_TV = {
    'Q5398426', 'Q1259759', 'Q581714',  # television series, miniseries, animated series
    'Q526877', 'Q15416', 'Q63952888',  # web series, television program, anime television series
}

Get = Callable[..., Any]


@dataclass
class AdaptationData:
    """ What a source says about a film or series. """
    kind: Literal['film', 'tv']
    orig_title: str
    title_fi: Optional[str]
    year_start: Optional[int]
    year_end: Optional[int]
    running: bool
    directors: list[str] = field(default_factory=list)
    channels: list[str] = field(default_factory=list)
    imdb_id: Optional[str] = None
    # 'movie/841' or 'tv/1399' (Wikidata P4947 / P4983): joins a Wikidata line to the work's TMDb line
    tmdb_id: Optional[str] = None


class AdaptationReadError(Exception):
    """ The source could not be read (network, HTTP error, unexpected data). """


class NotAnAdaptation(AdaptationReadError):
    """ The Wikidata item is not a film or a series (e.g. the book itself). """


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


def read_wikidata(qid: str, *, timeout: float = TIMEOUT, get: Get = requests.get) -> AdaptationData:
    """ A Wikidata film or series item; NotAnAdaptation for anything else. """
    entity = _entity(qid, get, timeout)
    claims = entity.get('claims', {})
    classes = {v['id'] for v in _values(claims, 'P31')}
    if classes & WIKIDATA_FILM:
        kind: Literal['film', 'tv'] = 'film'
    elif classes & WIKIDATA_TV:
        kind = 'tv'
    else:
        raise NotAnAdaptation(f'{NOT_AN_ADAPTATION}: {qid}')
    labels = entity.get('labels', {})
    titles = _values(claims, 'P1476')
    orig = (titles[0]['text'] if titles else None) or (labels.get('en') or {}).get('value') or _label(labels) or qid
    director_ids = [v['id'] for v in _values(claims, 'P57')]
    channel_ids = [v['id'] for v in _values(claims, 'P449')]
    names = _labels_of(director_ids + channel_ids, get, timeout)
    if kind == 'film':
        years = [y for y in (_year(v) for v in _values(claims, 'P577')) if y]
        start, end, running = (min(years) if years else None), None, False
    else:
        starts = [y for y in (_year(v) for v in _values(claims, 'P580')) if y]
        ends = [y for y in (_year(v) for v in _values(claims, 'P582')) if y]
        start = min(starts) if starts else None
        end = max(ends) if ends else None
        running = start is not None and end is None
    imdb = _values(claims, 'P345')
    tmdb_movie, tmdb_tv = _values(claims, 'P4947'), _values(claims, 'P4983')
    tmdb_id = f'movie/{tmdb_movie[0]}' if tmdb_movie else (f'tv/{tmdb_tv[0]}' if tmdb_tv else None)
    return AdaptationData(
        kind=kind, orig_title=orig, title_fi=_finnish((labels.get('fi') or {}).get('value'), orig),
        year_start=start, year_end=end, running=running,
        directors=[names[i] for i in director_ids if i in names],
        channels=[names[i] for i in channel_ids if i in names],
        imdb_id=imdb[0] if imdb else None, tmdb_id=tmdb_id)


def wikidata_fi_label(qid: str, *, timeout: float = TIMEOUT, get: Get = requests.get) -> Optional[str]:
    """ The item's Finnish label, or None. """
    return ((_entity(qid, get, timeout).get('labels', {}).get('fi')) or {}).get('value')


def read_tmdb(source_id: str, *, api_key: str, timeout: float = TIMEOUT, get: Get = requests.get) -> AdaptationData:
    """ A TMDb movie or series ('movie/841', 'tv/1399').

    Without a key nothing is requested and the error says so; the field
    mapping is added with the captured TMDb fixtures (plan Task 2b).
    """
    del timeout, get
    if not api_key:
        raise AdaptationReadError('TMDB_API_KEY puuttuu')
    raise AdaptationReadError(f'TMDb-lukija ei ole vielä käytössä: {source_id}')
