""" Sovitukset: films and TV series connected to works.

A work tagged with one of ADAPTATION_TAGS that has TMDb, Wikidata or IMDb
links, or a Wikipedia article stored as a film or series, is listed. A
Wikipedia link counts only when its row exists: rows are made by Lisää
sovitus and the edit form, never by a work save (a work's Wikipedia link is
usually the book's own article). TMDb and Wikidata items are read once into the adaptation
table, right after an admin's save makes a work tagged and linked
(read_new_adaptations); running series and failed reads are refreshed by
scripts/adaptations_refresh.py. IMDb is never read: its links are only
shown. Which works and links are listed is worked out from the current tags
and links on every request. Design: suomisf-ui
docs/ui-redesign/pages/sovitukset.md.
"""

import dataclasses
import datetime
import json
import os
import re
from typing import (Any, Callable, Dict, Iterator, List, Literal, Mapping,
                    Optional, Set, Tuple, Type)

from sqlalchemy import func, text, tuple_
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError

from app import app
from app.adaptation_links import ParsedLink, canonical_url, parse_adaptation_link
from app.adaptation_sources import (NOT_AN_ADAPTATION, AdaptationData,
                                    AdaptationReadError, NotAnAdaptation,
                                    read_derived, read_tmdb, read_wikidata,
                                    read_wikipedia, wikipedia_articles)
from app.impl import ResponseType
from app.impl_links import links_old_value
from app.impl_logs import log_changes, log_tag_change
from app.orm_decl import (Adaptation, Alias, Bookseries, BookseriesLink,
                          BookseriesTag, Log, Person, ShortStory,
                          StoryContributor, StoryLink, StoryTag, Tag, Work,
                          WorkContributor, WorkLink, WorkTag,
                          _work_shortstory_view)
from app.route_helpers import new_session
from app.thumbnails import thumb_src
from app.types import HttpResponseCode

class _AdaptationTags(Mapping):
    """ Tag id -> the kind of connection (elokuva, tv-sarja, kuunnelma).
    elokuva and tv-sarja have the same ids everywhere; kuunnelma (migration
    062) is looked up by name on first use, as its id differs between
    databases. A database without it simply has no radio tag. """
    FIXED = {401: 'elokuva', 424: 'tv-sarja'}
    BY_NAME = ('kuunnelma',)

    def __init__(self) -> None:
        self._tags: Optional[Dict[int, str]] = None

    def _load(self) -> Dict[int, str]:
        if self._tags is None:
            tags = dict(self.FIXED)
            session = new_session()
            try:
                for tag in session.query(Tag).filter(Tag.name.in_(self.BY_NAME)).order_by(Tag.id):
                    tags.setdefault(tag.id, tag.name)
            finally:
                session.close()
            self._tags = tags
        return self._tags

    def __getitem__(self, key: int) -> str:
        return self._load()[key]

    def __iter__(self) -> Iterator[int]:
        return iter(self._load())

    def __len__(self) -> int:
        return len(self._load())


ADAPTATION_TAGS = _AdaptationTags()

# The tag Lisää sovitus adds for each kind.
KIND_TAGS = {'film': 'elokuva', 'tv': 'tv-sarja', 'ep': 'tv-sarja', 'rad': 'kuunnelma'}

Readers = Dict[str, Callable[[str], AdaptationData]]

OwnerKind = Literal['work', 'bookseries', 'story']

# Who can own adaptation links; a story joins when it gets a link table.
OWNER_CLASSES: Dict[str, Type[Any]] = {
    'work': Work, 'bookseries': Bookseries, 'story': ShortStory}


def owner_object(session: Any, kind: OwnerKind,
                 owner_id: int) -> Optional[Any]:
    """ The work, series or story with the id, or None. """
    return session.get(OWNER_CLASSES[kind], owner_id)


def default_readers() -> Readers:
    """ The real readers; tests replace this function. """
    key = os.environ.get('TMDB_API_KEY', '')
    return {'tmdb': lambda sid: read_tmdb(sid, api_key=key),
            'wikidata': read_wikidata, 'wikipedia': read_wikipedia}


def _is_tagged(work: Any) -> bool:
    return any(t.id in ADAPTATION_TAGS for t in work.tags)


# Who a link belongs to: {kind, id, name}; name is the series name or the
# story title (shown as "Kirjasarjan sovitus:" / "Novellista:").
Owner = Dict[str, Any]
OwnedLink = Tuple[ParsedLink, str, Owner]


def _owner(kind: OwnerKind, obj: Any) -> Owner:
    name = obj.name if kind == 'bookseries' else obj.title
    return {'kind': kind, 'id': obj.id, 'name': name}


def _owned_links(kind: OwnerKind, obj: Any) -> List[OwnedLink]:
    owner = _owner(kind, obj)
    return [(parsed, url, owner) for parsed, url in _parsed_links(obj)]


def _parsed_links(work: Any) -> List[Tuple[ParsedLink, str]]:
    """ The work's adaptation links with the source's own address for each. """
    found = []
    for link in getattr(work, 'links', []):
        parsed = parse_adaptation_link(link.link)
        if parsed:
            found.append((parsed, canonical_url(parsed)))
    return found


def _store(session: Any, source: str, source_id: str, read: Callable[[str], AdaptationData]) -> None:
    """ Reads one item and writes its row; a failure is stored, not raised. """
    row = session.query(Adaptation).filter_by(source=source, source_id=source_id).first()
    if row is None:
        row = Adaptation(source=source, source_id=source_id)
        session.add(row)
    try:
        data = read(source_id)
    except AdaptationReadError as exp:
        app.logger.warning(f'Adaptation read failed {source}:{source_id}: {exp}')
        row.error = str(exp)
    else:
        for field in ('kind', 'orig_title', 'title_fi', 'series', 'year_start', 'year_end', 'running',
                      'directors', 'channels', 'imdb_id', 'tmdb_id', 'ext_ids'):
            setattr(row, field, getattr(data, field))
        row.error = None
    row.fetched_at = datetime.datetime.now()


def read_source_item(session: Any, source: str, source_id: str, readers: Optional[Readers] = None) -> None:
    """ Reads (or re-reads) one TMDb or Wikidata item into its row and commits. """
    _store(session, source, source_id, (readers or default_readers())[source])
    session.commit()


def read_new_adaptations(owner_id: int, *, kind: OwnerKind = 'work',
                         readers: Optional[Readers] = None) -> None:
    """ Reads a tagged work's, series' or story's new TMDb and Wikidata links.

    Called after a work or its tags are saved; never raises, so the save
    stands whatever the sources do.
    """
    try:
        session = new_session()
        work = owner_object(session, kind, owner_id)
        if work is None or not _is_tagged(work):
            return
        known = {(r.source, r.source_id) for r in session.query(Adaptation.source, Adaptation.source_id)}
        todo = [(p['source'], p['source_id']) for p, _ in _parsed_links(work)
                if p['source'] in ('tmdb', 'wikidata') and (p['source'], p['source_id']) not in known]
        if not todo:
            return
        readers = readers or default_readers()
        for source, source_id in dict.fromkeys(todo):
            _store(session, source, source_id, readers[source])
        session.commit()
    except Exception as exp:  # pylint: disable=broad-except
        app.logger.error(f'read_new_adaptations({kind} {owner_id}): {exp}')


REFRESH_AFTER = datetime.timedelta(days=30)


def due_for_refresh(session: Any, now: datetime.datetime) -> List[Any]:
    """ Rows the daily job reads again: running series over 30 days old, failed reads,
    and Wikidata items rejected as not a film or series over 30 days ago.
    """
    old = Adaptation.fetched_at < now - REFRESH_AFTER
    rows = session.query(Adaptation).filter(
        ((Adaptation.running.is_(True)) & (Adaptation.error.is_(None)) & old)
        | ((Adaptation.error.isnot(None)) & (~Adaptation.error.startswith(NOT_AN_ADAPTATION)))
        # a rejection is checked again monthly: the accepted classes may have grown
        | (Adaptation.error.startswith(NOT_AN_ADAPTATION) & old)
        # a Wikidata item read before migration 056 has no Elonet / IA ids yet: read once more
        | ((Adaptation.source == 'wikidata') & (Adaptation.error.is_(None))
           & ~Adaptation.ext_ids.has_key('_v'))).all()
    return rows


def unread_links(session: Any) -> List[Tuple[str, str]]:
    """ Unread TMDb and Wikidata items of tagged works, series, stories. """
    known = {(r.source, r.source_id) for r in session.query(Adaptation.source, Adaptation.source_id)}
    owners = [o for cls in OWNER_CLASSES.values()
              for o in session.query(cls).filter(
                  cls.tags.any(Tag.id.in_(list(ADAPTATION_TAGS)))).all()]
    found = [(p['source'], p['source_id']) for w in owners
             for p, _ in _parsed_links(w)
             if p['source'] in ('tmdb', 'wikidata')]
    return [item for item in dict.fromkeys(found) if item not in known]


def refresh(session: Any, now: datetime.datetime, readers: Optional[Readers] = None) -> List[str]:
    """ The daily job's work: re-read due rows, read unread links; one report line each. """
    readers = readers or default_readers()
    todo = [(r.source, r.source_id) for r in due_for_refresh(session, now)] + unread_links(session)
    report = []
    for source, source_id in dict.fromkeys(todo):
        try:
            _store(session, source, source_id, readers[source])
            session.commit()
        except Exception as exp:  # pylint: disable=broad-except
            # one broken item (an unexpected response, a row inserted by a save at the same
            # moment) must not stop the items after it, day after day
            session.rollback()
            report.append(f'failed {source}:{source_id}: {exp}')
            continue
        row = session.query(Adaptation).filter_by(source=source, source_id=source_id).one()
        if row.error:
            report.append(f'failed {source}:{source_id}: {row.error}')
        else:
            years = f'{row.year_start or ""}' + (
                f'–{row.year_end}' if row.year_end else ('–' if row.running else ''))
            report.append(f'read {source}:{source_id}: {row.title_fi or row.orig_title} {years}'.rstrip())
    return report


def _line(key: str, kind: Optional[str] = None) -> Dict[str, Any]:
    return {'key': key, 'kind': kind, 'title_fi': None, 'orig_title': None, 'series': None, 'year_start': None,
            'year_end': None, 'running': False, 'directors': [], 'channels': [], 'links': [],
            'read': False, 'tmdb_data': False, '_imdb': None, '_ext': {}, '_srcs': []}


def _fill(line: Dict[str, Any], row: Any) -> None:
    for field in ('kind', 'title_fi', 'orig_title', 'series', 'year_start', 'year_end', 'running'):
        line[field] = getattr(row, field)
    line['directors'] = list(row.directors or [])
    line['channels'] = list(row.channels or [])
    line['_imdb'] = row.imdb_id
    line['_ext'] = {**line['_ext'], **(row.ext_ids or {})}
    line['read'] = True


def _add_link(line: Dict[str, Any], source: str, url: str, sid: str,
              owner: Owner) -> None:
    entry = next((l for l in line['links'] if l['url'] == url), None)
    if entry is None:
        entry = {'source': source, 'url': url, '_owners': []}
        line['links'].append(entry)
    if owner not in entry['_owners']:
        entry['_owners'].append(owner)
    if (source, sid) not in line['_srcs']:
        line['_srcs'].append((source, sid))


def _via(line: Dict[str, Any], order: List[Owner]) -> Optional[Owner]:
    """ The nearest series among the line's link owners, else a story,
    else None (the work's own line); `order` is nearest first. """
    owners = [o for l in line['links'] for o in l['_owners']]
    for kind in ('bookseries', 'story'):
        found = [o for o in order if o['kind'] == kind and o in owners]
        if found:
            return found[0]
    return None


def _lines(links: List[OwnedLink], rows: Dict[Tuple[str, str], Any],
           own: Optional[Owner] = None) -> List[Dict[str, Any]]:
    """ One line per adaptation (spec point 7): TMDb first, then Wikipedia and Wikidata, then IMDb links
    join by IMDb id. A Wikipedia link without a usable row is no adaptation link. """
    lines: Dict[str, Dict[str, Any]] = {}
    by_imdb = lambda imdb: next((l for l in lines.values() if imdb and l['_imdb'] == imdb), None)
    def by_ext(source: str, sid: str) -> Optional[Dict[str, Any]]:
        for line in lines.values():
            ext = line['_ext']
            if ext.get(source) == sid or (source == 'archive' and sid in (ext.get('archive_ids') or '').split()):
                return line
        return None
    for source in ('tmdb', 'wikipedia', 'wikidata', 'imdb', 'elonet', 'archive'):
        for parsed, url, owner in links:
            if parsed['source'] != source:
                continue
            sid = parsed['source_id']
            key = f'{source}:{sid}'
            if key in lines:
                _add_link(lines[key], source, url, sid, owner)
                continue
            if source in ('imdb', 'elonet', 'archive'):
                # links that are never read: they join the line that knows their id, else stand alone
                target = by_imdb(sid) if source == 'imdb' else by_ext(source, sid)
                if target:
                    _add_link(target, source, url, sid, owner)
                else:
                    lines[key] = _line(key)
                    _add_link(lines[key], source, url, sid, owner)
                continue
            if source == 'wikidata':
                # the item of a Wikipedia line already shown
                target = next((ln for ln in lines.values() if ln['_ext'].get('wikidata') == sid), None)
                if target:
                    _add_link(target, source, url, sid, owner)
                    continue
            row = rows.get((source, sid))
            if source in ('wikidata', 'wikipedia') and row is not None \
                    and (row.error or '').startswith(NOT_AN_ADAPTATION):
                continue
            # a row with data stays usable when a later re-read failed: the details shown stay
            usable = row is not None and row.kind is not None
            if source == 'wikipedia' and not usable:
                continue
            if source in ('wikidata', 'wikipedia') and usable:
                target = by_imdb(row.imdb_id) or lines.get(f'tmdb:{row.tmdb_id}')
                if target:
                    _add_link(target, source, url, sid, owner)
                    target['_ext'] = {**target['_ext'], **(row.ext_ids or {})}
                    if not target['read']:
                        # the TMDb item is not read (yet): its line shows what Wikidata says
                        _fill(target, row)
                    elif not target['title_fi'] and row.title_fi:
                        target['title_fi'] = row.title_fi
                    continue
            line = _line(key, ('film' if sid.startswith('movie/') else 'tv') if source == 'tmdb' else None)
            if usable:
                _fill(line, row)
                line['tmdb_data'] = source == 'tmdb'
            _add_link(line, source, url, sid, owner)
            lines[key] = line
    _join_by_hand(lines, rows)
    # the owner whose page this is is no line's via
    order = [o for o in {id(o): o for _, _, o in links}.values()
             if o != own]
    for line in lines.values():
        _apply_overrides(line, rows)
        line['_via'] = _via(line, order)
    result = sorted(lines.values(), key=lambda l: (l['year_start'] is None, l['year_start'] or 0))
    for line in result:
        del line['_imdb']
        del line['_ext']
    return result


def _join_by_hand(lines: Dict[str, Dict[str, Any]], rows: Dict[Tuple[str, str], Any]) -> None:
    """ Merges a line into the line its row was joined to by hand (adaptation.joined_to, set when an admin saves
    links together on one card): the sources gave no shared IMDb or TMDb id. The line joined to keeps its key. """
    def holding(key: str) -> Optional[Dict[str, Any]]:
        pair = _key_pair(key)
        return next((ln for ln in lines.values() if pair in ln['_srcs']), None)
    changed = True
    while changed:
        changed = False
        for key, line in list(lines.items()):
            joined = next((row.joined_to for pair in line['_srcs']
                           if (row := rows.get(pair)) is not None and row.joined_to), None)
            target = holding(joined) if joined else None
            if target is None or target is line:
                continue
            for link in line['links']:
                for owner in link['_owners']:
                    _add_link(target, link['source'], link['url'], _sid(link['url']), owner)
            target['_srcs'] += [p for p in line['_srcs'] if p not in target['_srcs']]
            target['_ext'] = {**line['_ext'], **target['_ext']}
            target['_imdb'] = target['_imdb'] or line['_imdb']
            if not target['read'] and line['read']:
                for field in ('kind', 'title_fi', 'orig_title', 'series', 'year_start', 'year_end', 'running',
                              'directors', 'channels'):
                    target[field] = line[field]
                target['read'] = True
            elif not target['title_fi'] and line['title_fi']:
                target['title_fi'] = line['title_fi']
            del lines[key]
            changed = True
            break


def _sid(url: str) -> str:
    """ The source id of a canonical adaptation address. """
    parsed = parse_adaptation_link(url)
    return parsed['source_id'] if parsed else url


# Fields an admin may type over the source's (Muokkaa sovituksia); a key present is an override.
OVERRIDE_FIELDS = ('kind', 'title_fi', 'orig_title', 'series', 'directors', 'channels', 'year_start', 'year_end',
                   'running')


def _key_pair(key: str) -> Tuple[str, str]:
    """ ('tmdb', 'movie/841') from the line key 'tmdb:movie/841' ('wikipedia:fi:X' keeps its colon). """
    source, sid = key.split(':', 1)
    return source, sid


def _apply_overrides(line: Dict[str, Any], rows: Dict[Tuple[str, str], Any]) -> None:
    """ The overrides of every row joined into the line, the key row's last (it wins): an override
    typed on the article's row still applies after a TMDb link takes the line over. """
    line['_source'] = {f: (list(line[f]) if isinstance(line[f], list) else line[f]) for f in OVERRIDE_FIELDS}
    target = _key_pair(line['key'])
    merged: Dict[str, Any] = {}
    for pair in [p for p in line['_srcs'] if p != target] + [target]:
        row = rows.get(pair)
        if row is not None and getattr(row, 'overrides', None):
            merged.update({k: v for k, v in row.overrides.items() if k in OVERRIDE_FIELDS})
    for field, value in merged.items():
        line[field] = list(value) if isinstance(value, list) else value
    line['overridden'] = sorted(merged)
    line['target'] = {'source': target[0], 'source_id': target[1]}
    if merged:
        # details typed by hand are details to show, also on an IMDb-only or unread line
        line['read'] = True


def _strip_owners(links: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{k: v for k, v in l.items() if k != '_owners'} for l in links]


def _public(lines: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    for line in lines:
        line.pop('_source', None)
        line.pop('_srcs', None)
        line['links'] = _strip_owners(line['links'])
        line['via'] = line.pop('_via', None)
    return lines


def _rows_for(session: Any, links: List[Any]) -> Dict[Tuple[str, str], Any]:
    # imdb / elonet / archive rows exist only to hold overrides
    pairs = list({(p['source'], p['source_id']) for p, *_ in links})
    if not pairs:
        return {}
    return {(r.source, r.source_id): r for r in session.query(Adaptation).filter(
        tuple_(Adaptation.source, Adaptation.source_id).in_(pairs))}


def stored_wikipedia_links(session: Any) -> List[str]:
    """ The addresses of the Wikipedia articles stored as films or series: the only
    Wikipedia links that are adaptation links. """
    rows = session.query(Adaptation.source_id).filter(
        Adaptation.source == 'wikipedia', Adaptation.kind.isnot(None),
        ~func.coalesce(Adaptation.error, '').startswith(NOT_AN_ADAPTATION)).all()
    return [canonical_url({'source': 'wikipedia', 'source_id': r.source_id}) for r in rows]


def series_chain(session: Any,  # pylint: disable=unused-argument
                 work: Any) -> List[Any]:
    """ The work's series, then its parents; stops on a repeat (a cycle in
    parent_id must not hang a page). """
    chain: List[Any] = []
    series = work.bookseries
    while series is not None and series not in chain:
        chain.append(series)
        series = series.partof
    return chain


def _tagged_stories(session: Any, work: Any) -> List[Any]:
    """ The tagged stories in the work (`work_shortstory`), in the
    work's story order. Stories loaded with the work (a listing loads
    them for every work at once) are used as they are; else one query
    fetches the tagged ones with their links and tags. """
    if 'stories' in work.__dict__:
        stories = work.stories
    else:
        view = _work_shortstory_view
        stories = session.query(ShortStory).join(
            view, view.c.shortstory_id == ShortStory.id).filter(
                view.c.work_id == work.id,
                ShortStory.tags.any(Tag.id.in_(list(ADAPTATION_TAGS)))
        ).options(selectinload(ShortStory.links),
                  selectinload(ShortStory.tags)).order_by(
                      view.c.order_num, ShortStory.id).all()
    return [s for s in stories if _is_tagged(s)]


def owner_lines(session: Any, kind: OwnerKind, obj: Any,
                rows: Optional[Dict[Tuple[str, str], Any]] = None,
                private: bool = False,
                inherited: bool = True) -> List[Dict[str, Any]]:
    """ A work's, series' or story's adaptation lines: its own links (if
    it is tagged) and, for a work, its series chain's links and the links
    of the stories in it (each series or story only if tagged), joined in
    one pass. The work needs no tag of its own for inherited lines.
    `rows`: the adaptation rows already loaded for a listing (else they
    are queried).
    `private`: keep the source values, joined rows and link owners the
    edit form needs.
    `inherited`: False gives the owner's own lines only. """
    links = _owned_links(kind, obj) if _is_tagged(obj) else []
    if inherited and kind == 'work':
        for series in series_chain(session, obj):
            if _is_tagged(series):
                links += _owned_links('bookseries', series)
        for story in _tagged_stories(session, obj):
            links += _owned_links('story', story)
    if not links:
        return []
    lines = _lines(links, _rows_for(session, links) if rows is None
                   else rows, own=_owner(kind, obj))
    return lines if private else _public(lines)


def work_adaptation_lines(session: Any, work: Any,
                          rows: Optional[Dict[Tuple[str, str], Any]] = None,
                          private: bool = False,
                          inherited: bool = True) -> List[Dict[str, Any]]:
    """ The work's adaptation lines (owner_lines of the work). """
    return owner_lines(session, 'work', work, rows, private, inherited)


def _covers(session: Any, works: List[Any]) -> Dict[int, str]:
    """ The chosen cover, else the earliest edition's first cover, as on other lists. """
    ids = [w.id for w in works]
    if not ids:
        return {}
    covers = {c.work_id: c.image_src for c in session.execute(text(
        'SELECT DISTINCT ON (e.work_id) e.work_id, i.image_src '
        'FROM edition e JOIN editionimage i ON i.edition_id = e.id '
        'WHERE e.work_id = ANY(:ids) '
        'ORDER BY e.work_id, e.pubyear, e.editionnum NULLS LAST, '
        'e.version NULLS FIRST, e.id, i.id'), {'ids': ids})}
    chosen = [w.cover_image_id for w in works if w.cover_image_id]
    if chosen:
        srcs = {r.id: r.image_src for r in session.execute(text(
            'SELECT id, image_src FROM editionimage WHERE id = ANY(:ids)'), {'ids': chosen})}
        for w in works:
            if w.cover_image_id in srcs:
                covers[w.id] = srcs[w.cover_image_id]
    return covers


def _chain_ids(start: Optional[int],
               parents: Dict[int, Optional[int]]) -> List[int]:
    """ The series and its parents by id; stops on a cycle. """
    chain: List[int] = []
    while start is not None and start not in chain:
        chain.append(start)
        start = parents.get(start)
    return chain


def _children(parents: Dict[int, Optional[int]]) -> Dict[int, List[int]]:
    found: Dict[int, List[int]] = {}
    for sid, parent in parents.items():
        if parent is not None:
            found.setdefault(parent, []).append(sid)
    return found


def _subtree(top: int, children: Dict[int, List[int]]) -> List[int]:
    """ The series and every sub-series below it, the series first. """
    found: List[int] = []
    todo = [top]
    while todo:
        sid = todo.pop()
        if sid not in found:
            found.append(sid)
            # depth first: a sub-series' own sub-series come right after it
            todo.extend(reversed(children.get(sid, [])))
    return found


def _series_works(session: Any, series: Dict[int, Any],
                  parents: Dict[int, Optional[int]]) -> List[Any]:
    """ The works of the listed series and their sub-series, one query. """
    if not series:
        return []
    children = _children(parents)
    below = {sid for top in series for sid in _subtree(top, children)}
    return session.query(Work).filter(Work.bookseries_id.in_(below)).options(
        selectinload(Work.genres)).all()


def _own_lines(links: List[OwnedLink], rows: Dict[Tuple[str, str], Any],
               own: Owner) -> List[Dict[str, Any]]:
    """ The lines that are the owner's own: a line joined with a series
    line further up the chain is shown on that series' item. """
    if not any(o == own for *_, o in links):
        return []
    return _public([ln for ln in _lines(links, rows, own=own)
                    if ln['_via'] is None])


def _series_lines(links: List[OwnedLink],
                  rows: Dict[Tuple[str, str], Any], own: Owner,
                  above: List[int]) -> List[Dict[str, Any]]:
    """ The series' lines: those holding a link of the series and joined
    with no line of a series `above` it (that one shows it). Its works'
    and sub-series' links are in the pass too, so a line their items
    dropped shows them here. """
    kept = []
    for line in _lines(links, rows, own=own):
        owners = [o for l in line['links'] for o in l['_owners']]
        if own in owners and not any(
                o['kind'] == 'bookseries' and o['id'] in above
                for o in owners):
            # a sub-series' link in it names no via: the line is ours
            line['_via'] = None
            kept.append(line)
    return _public(kept)


def _first_cover(series_id: int, members: List[Any],
                 covers: Dict[int, str]) -> Optional[str]:
    """ The cover of the first book in the series that has one: the
    series' own books before its sub-series', then series order number,
    then pubyear, then id. Number 0 is outside the numbering (an omnibus,
    a companion book) and sorts with the unnumbered, after 1, 2, … """
    with_cover = [w for w in members if w.id in covers]
    if not with_cover:
        return None
    first = min(with_cover, key=lambda w: (
        w.bookseries_id != series_id,
        not w.bookseriesorder, w.bookseriesorder or 0,
        w.pubyear is None, w.pubyear or 0, w.id))
    return covers[first.id]


def _series_item(obj: Any, members: List[Any],
                 lines: List[Dict[str, Any]],
                 src: Optional[str] = None) -> Dict[str, Any]:
    """ A series item; filters use its works' authors, genres and years.
    The cover is its first book's (_first_cover). """
    genres: List[Dict[str, Any]] = []
    for genre in (g for w in members for g in w.genres):
        entry = {'abbr': genre.abbr, 'name': genre.name}
        if entry not in genres:
            genres.append(entry)
    return {
        'owner_kind': 'bookseries', 'id': obj.id, 'name': obj.name,
        'genres': genres,
        'authors': list(dict.fromkeys(
            w.author_str for w in members if w.author_str)),
        'years': list(dict.fromkeys(
            w.pubyear for w in members if w.pubyear)),
        'works': [{'id': w.id, 'title': w.title, 'pubyear': w.pubyear}
                  for w in members],
        'cover': ({'image_src': src, 'thumb_src': thumb_src(src)}
                  if src else None),
        'lines': lines,
    }


def _work_item(work: Any, lines: List[Dict[str, Any]],
               src: Optional[str]) -> Dict[str, Any]:
    return {
        'owner_kind': 'work',
        'id': work.id, 'title': work.title, 'pubyear': work.pubyear,
        'author_str': work.author_str,
        'genres': [{'abbr': g.abbr, 'name': g.name} for g in work.genres],
        'bookseries': ({'id': work.bookseries.id,
                        'name': work.bookseries.name}
                       if work.bookseries else None),
        'cover': ({'image_src': src, 'thumb_src': thumb_src(src)}
                  if src else None),
        'lines': lines,
    }


def _by_series(works: List[Any]) -> Dict[int, List[Any]]:
    """ Each series' own works in series order. """
    found: Dict[int, List[Any]] = {}
    for work in works:
        found.setdefault(work.bookseries_id, []).append(work)
    for group in found.values():
        group.sort(key=lambda w: (w.bookseriesorder is None,
                                  w.bookseriesorder or 0,
                                  w.pubyear or 0, w.id))
    return found


def _tree_links(chain: List[int], tree: List[int], members: List[Any],
                series_links: Dict[int, List[OwnedLink]],
                work_links: Dict[int, List[OwnedLink]],
                stories_in: Dict[int, List[OwnedLink]]) -> List[OwnedLink]:
    """ The links a series' lines are built over: the series and its
    parents (`chain`), its tagged sub-series (`tree` after the series),
    its and their tagged works (`members`), and the tagged stories in
    any of those works (`stories_in`: work id -> the stories' links, in
    story id order), so a line a work shows through the series and a
    story keeps the story's link here. The maps hold the tagged owners
    only. """
    return [link for sid in chain for link in series_links.get(sid, [])] \
        + [link for sid in tree[1:] for link in series_links.get(sid, [])] \
        + [link for w in members for link in work_links.get(w.id, [])] \
        + [link for w in members for link in stories_in.get(w.id, [])]


def _stories_in(stories: List[Any]) -> Dict[int, List[OwnedLink]]:
    """ Work id -> the links of the given (tagged) stories in it, the
    stories in id order. """
    found: Dict[int, List[OwnedLink]] = {}
    for story in sorted(stories, key=lambda s: s.id):
        links = _owned_links('story', story)
        for work in story.works:
            found.setdefault(work.id, []).extend(links)
    return found


def series_page_lines(session: Any, obj: Any) -> List[Dict[str, Any]]:
    """ A series' lines for its page, built as its Sovitukset item's:
    its works' and sub-series' links join its lines, and a line of a
    series above it is left to that series. """
    parents: Dict[int, Optional[int]] = dict(session.query(
        Bookseries.id, Bookseries.parent_id).all())
    chain = _chain_ids(obj.id, parents)
    tree = _subtree(obj.id, _children(parents))
    tagged = Tag.id.in_(list(ADAPTATION_TAGS))
    series = session.query(Bookseries).filter(
        Bookseries.id.in_(set(chain) | set(tree)),
        Bookseries.tags.any(tagged)).options(
            selectinload(Bookseries.links)).all()
    works = session.query(Work).filter(
        Work.bookseries_id.in_(tree)).options(
            selectinload(Work.links), selectinload(Work.tags)).all()
    by_series = _by_series(works)
    # the works in the listing's order, so the lines come out the same
    members = [w for sid in tree for w in by_series.get(sid, [])]
    stories = session.query(ShortStory).filter(
        ShortStory.works.any(Work.bookseries_id.in_(tree)),
        ShortStory.tags.any(tagged)).options(
            selectinload(ShortStory.links),
            selectinload(ShortStory.works)).all()
    links = _tree_links(
        chain, tree, members,
        {s.id: _owned_links('bookseries', s) for s in series},
        {w.id: _owned_links('work', w) for w in works if _is_tagged(w)},
        _stories_in(stories))
    return _series_lines(links, _rows_for(session, links),
                         _owner('bookseries', obj), chain[1:])


def _series_items(series: Dict[int, Any], parents: Dict[int, Optional[int]],
                  works: List[Any], rows: Dict[Tuple[str, str], Any],
                  links_of: Callable[[List[int], List[Any]],
                                     List[OwnedLink]],
                  covers: Dict[int, str]) -> List[Dict[str, Any]]:
    """ One item per listed series: its own lines and every work of it
    and its sub-series, in series order. `links_of(series and
    sub-series ids, works)`:
    the links its lines are built over; `covers` the works' covers
    (_covers). """
    children = _children(parents)
    by_series = _by_series(works)

    def first_year(sid: int) -> Tuple[bool, int, int]:
        years = [w.pubyear for w in by_series.get(sid, []) if w.pubyear]
        return (not years, min(years) if years else 0, sid)
    for kids in children.values():
        kids.sort(key=first_year)
    items = []
    for sid, obj in series.items():
        tree = _subtree(sid, children)
        members = [w for s in tree for w in by_series.get(s, [])]
        lines = _series_lines(links_of(tree, members), rows,
                              _owner('bookseries', obj),
                              _chain_ids(sid, parents)[1:])
        if lines:
            items.append(_series_item(obj, members, lines,
                                      _first_cover(sid, members, covers)))
    return items


def _story_lines(links: List[OwnedLink], rows: Dict[Tuple[str, str], Any],
                 own: Owner) -> List[Dict[str, Any]]:
    """ The story's lines: those holding a link of the story. Its
    collections' links and their series chains' are in the pass: a
    collection's link joined with the story's line shows here (the
    collection's item drops the line), and a line joined with a series'
    line has that series as its via and is left to the series' item
    (series win over stories, as on the work page). """
    return _public([
        ln for ln in _lines(links, rows, own=own) if ln['_via'] is None
        and any(own in x['_owners'] for x in ln['links'])])


def story_page_lines(session: Any, obj: Any) -> List[Dict[str, Any]]:
    """ A story's lines for its page, built as its Sovitukset item's:
    its collections' own links and their series chains' are in the
    pass (as adaptation_listing builds them). """
    if not _is_tagged(obj):
        return []
    links = _owned_links('story', obj)
    for work in obj.works:
        if _is_tagged(work):
            links += _owned_links('work', work)
        links += [link for series in series_chain(session, work)
                  if _is_tagged(series)
                  for link in _owned_links('bookseries', series)]
    return _story_lines(links, _rows_for(session, links),
                        _owner('story', obj))


def _story_item(story: Any, lines: List[Dict[str, Any]]) -> Dict[str, Any]:
    """ A story item; filters use the story's own authors, genres and
    year; it groups by author_str, in the form of Work.author_str. """
    authors = [p.name for p in story.authors]
    return {
        'owner_kind': 'story', 'id': story.id, 'title': story.title,
        'pubyear': story.pubyear,
        'authors': authors,
        'author_str': ' & '.join(authors),
        'genres': [{'abbr': g.abbr, 'name': g.name} for g in story.genres],
        'collections': [{'id': w.id, 'title': w.title, 'pubyear': w.pubyear}
                        for w in sorted(story.works, key=lambda w: (
                            w.pubyear is None, w.pubyear or 0, w.id))],
        'lines': lines,
    }


def adaptation_listing() -> ResponseType:
    """ Every tagged work, book series and short story with adaptation
    lines of its own, for the Sovitukset page. A line joined with a
    series' line is shown once, on the item of the series highest up the
    chain; a collection's line joined with a story's line is shown on the
    story's item; a line holding both a series' and a story's link goes
    to the series. """
    session = new_session()
    try:
        result = _listing_items(session)
    except SQLAlchemyError as exp:
        app.logger.error(f'adaptation_listing: {exp}')
        return ResponseType('adaptation_listing: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType(result, HttpResponseCode.OK.value)


def _listing_items(session: Any) -> List[Dict[str, Any]]:
    """ The Sovitukset page's items (adaptation_listing). """
    # each kind of data in one query: a fixed number of queries
    # however many works and series there are
    tagged = Tag.id.in_(list(ADAPTATION_TAGS))
    works = session.query(Work).filter(Work.tags.any(tagged)).options(
        selectinload(Work.links), selectinload(Work.tags),
        selectinload(Work.genres),
        selectinload(Work.bookseries)).all()
    works = [w for w in works if _parsed_links(w)]
    series = {s.id: s for s in session.query(Bookseries).filter(
        Bookseries.tags.any(tagged)).options(
            selectinload(Bookseries.links),
            selectinload(Bookseries.tags)).all() if _parsed_links(s)}
    stories = [s for s in session.query(ShortStory).filter(
        ShortStory.tags.any(tagged)).options(
            selectinload(ShortStory.links),
            selectinload(ShortStory.tags),
            selectinload(ShortStory.genres),
            selectinload(ShortStory.authors),
            selectinload(ShortStory.works)).all() if _parsed_links(s)]
    stories_in = _stories_in(stories)
    parents: Dict[int, Optional[int]] = dict(session.query(
        Bookseries.id, Bookseries.parent_id).all())
    series_links = {sid: _owned_links('bookseries', s)
                    for sid, s in series.items()}

    def chain_links(start: Optional[int]) -> List[OwnedLink]:
        return [link for sid in _chain_ids(start, parents)
                for link in series_links.get(sid, [])]
    # the tagged works' links, loaded once for both kinds of item
    work_links = {w.id: _owned_links('work', w) for w in works}

    def links_of(tree: List[int],
                 members: List[Any]) -> List[OwnedLink]:
        return _tree_links(_chain_ids(tree[0], parents), tree, members,
                           series_links, work_links, stories_in)
    rows = _rows_for(session, [
        p for w in works for p in _parsed_links(w)] + [
        link for links in series_links.values() for link in links] + [
        p for s in stories for p in _parsed_links(s)])
    members = _series_works(session, series, parents)
    # one pass for both kinds of item: the query count stays fixed
    covers = _covers(session, works + [
        w for w in members if w.id not in work_links])
    result = []
    for work in works:
        lines = _own_lines(
            work_links[work.id] + chain_links(work.bookseries_id)
            + stories_in.get(work.id, []),
            rows, _owner('work', work))
        if not lines:
            continue
        result.append(_work_item(work, lines, covers.get(work.id)))
    result += _series_items(series, parents, members, rows, links_of,
                            covers)
    for story in stories:
        lines = _story_lines(
            _owned_links('story', story) + [
                link for w in story.works
                for link in work_links.get(w.id, [])
                + chain_links(w.bookseries_id)],
            rows, _owner('story', story))
        if lines:
            result.append(_story_item(story, lines))
    return result


def _person_owners(session: Any, person_id: int
                   ) -> Optional[Tuple[Set[int], Set[int]]]:
    """ The ids of the works and stories the person or a pen name of
    theirs wrote (role 1), or None when none of them, nor a series in
    the chain of those works' series, has an adaptation tag: then the
    listing need not be built. """
    ids = [person_id] + [a.alias for a in session.query(Alias).filter(
        Alias.realname == person_id)]
    work_ids = {w for (w,) in session.query(WorkContributor.work_id).filter(
        WorkContributor.person_id.in_(ids), WorkContributor.role_id == 1)}
    story_ids = {s for (s,) in session.query(
        StoryContributor.shortstory_id).filter(
            StoryContributor.person_id.in_(ids),
            StoryContributor.role_id == 1)}
    tags = list(ADAPTATION_TAGS)
    if work_ids and session.query(WorkTag.work_id).filter(
            WorkTag.work_id.in_(work_ids),
            WorkTag.tag_id.in_(tags)).first():
        return work_ids, story_ids
    if story_ids and session.query(StoryTag.shortstory_id).filter(
            StoryTag.shortstory_id.in_(story_ids),
            StoryTag.tag_id.in_(tags)).first():
        return work_ids, story_ids
    series_ids = {b for (b,) in session.query(Work.bookseries_id).filter(
        Work.id.in_(work_ids), Work.bookseries_id.isnot(None))}
    if series_ids:
        parents: Dict[int, Optional[int]] = dict(session.query(
            Bookseries.id, Bookseries.parent_id).all())
        chains = {c for sid in series_ids for c in _chain_ids(sid, parents)}
        if session.query(BookseriesTag.bookseries_id).filter(
                BookseriesTag.bookseries_id.in_(chains),
                BookseriesTag.tag_id.in_(tags)).first():
            return work_ids, story_ids
    return None


def person_adaptations(person_id: int) -> ResponseType:
    """ The Sovitukset items of one person's page: the listing's works
    and stories they or a pen name of theirs wrote (role 1; editors,
    translators and Esiintyy don't count) and book series with such a
    work. """
    session = new_session()
    try:
        if not session.query(Person.id).filter(
                Person.id == person_id).first():
            return ResponseType('Henkilöä ei löydy.',
                                HttpResponseCode.NOT_FOUND.value)
        owners = _person_owners(session, person_id)
        if owners is None:
            return ResponseType([], HttpResponseCode.OK.value)
        work_ids, story_ids = owners
        result = [item for item in _listing_items(session) if (
            item['id'] in work_ids if item['owner_kind'] == 'work'
            else item['id'] in story_ids if item['owner_kind'] == 'story'
            else any(w['id'] in work_ids for w in item['works']))]
    except SQLAlchemyError as exp:
        app.logger.error(f'person_adaptations: {exp}')
        return ResponseType('person_adaptations: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType(result, HttpResponseCode.OK.value)


def owner_adaptations(kind: OwnerKind, owner_id: int) -> ResponseType:
    """ One work's, series' or story's adaptation lines, for its page (a
    series' or story's as its Sovitukset item's). """
    session = new_session()
    try:
        obj = owner_object(session, kind, owner_id)
        if obj is None:
            return ResponseType(OWNER_SPECS[kind].not_found,
                                HttpResponseCode.NOT_FOUND.value)
        if kind == 'bookseries':
            lines = series_page_lines(session, obj)
        elif kind == 'story':
            lines = story_page_lines(session, obj)
        else:
            lines = owner_lines(session, kind, obj)
        return ResponseType(lines, HttpResponseCode.OK.value)
    except SQLAlchemyError as exp:
        app.logger.error(f'owner_adaptations({kind} {owner_id}): {exp}')
        return ResponseType('owner_adaptations: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)


# --- Lisää sovitus: add an adaptation to a work from a Wikidata id or a Wikipedia address ---------------------------

LINK_DESCRIPTIONS = {'wikidata': 'Wikidata', 'tmdb': 'TMDb', 'imdb': 'IMDb', 'elonet': 'Elonet',
                     'archive': 'Internet Archive', 'wikipedia': 'Wikipedia'}
_QID = re.compile(r'^(?:(?:https?://)?(?:www\.|m\.)?wikidata\.org/(?:wiki|entity)/)?(Q\d+)/?(?:[?#].*)?$', re.IGNORECASE)


@dataclasses.dataclass(frozen=True)
class OwnerSpec:
    """ Where an owner's links and tags are stored and how it is named. """
    link_class: Type[Any]
    tag_class: Type[Any]
    fk: str  # the owner's id column in both tables
    name_field: str  # for the change history
    not_found: str
    no_tag: str


# Owners the edit routes serve.
OWNER_SPECS: Dict[str, OwnerSpec] = {
    'work': OwnerSpec(WorkLink, WorkTag, 'work_id', 'title',
                      'Teosta ei löydy.',
                      'Teokselta puuttuu tagi elokuva tai tv-sarja.'),
    'bookseries': OwnerSpec(
        BookseriesLink, BookseriesTag, 'bookseries_id', 'name',
        'Kirjasarjaa ei löydy.',
        'Kirjasarjalta puuttuu tagi elokuva tai tv-sarja.'),
    'story': OwnerSpec(StoryLink, StoryTag, 'shortstory_id', 'title',
                       'Novellia ei löydy.',
                       'Novellilta puuttuu tagi elokuva tai tv-sarja.'),
}

# A work's links of a line that come from its series or a story are
# edited there; the answer when a work save tries to change one.
INHERITED_REFUSALS = {
    'bookseries': 'Kirjasarjan linkkejä muokataan kirjasarjan sivulla.',
    'story': 'Novellin linkkejä muokataan novellin sivulla.',
}


def _new_link(spec: OwnerSpec, owner_id: int, parsed: ParsedLink) -> Any:
    return spec.link_class(**{spec.fk: owner_id},
                           link=canonical_url(parsed),
                           description=LINK_DESCRIPTIONS[parsed['source']])


def parse_qid(text_in: str) -> Optional[str]:
    """ 'Q114819' from 'Q114819', 'q114819', ' Q114819 ' or a Wikidata address (with or without the scheme,
    a query string or a fragment, as a browser copies it); None otherwise. """
    m = _QID.match((text_in or '').strip())
    return m[1].upper() if m else None


def parse_adaptation_input(text_in: str) -> Optional[ParsedLink]:
    """ What Lisää sovitus was given: a Wikidata item (as parse_qid reads it) or a Finnish or
    English Wikipedia article address; None otherwise. """
    qid = parse_qid(text_in)
    if qid:
        return {'source': 'wikidata', 'source_id': qid}
    parsed = parse_adaptation_link(text_in)
    return parsed if parsed and parsed['source'] == 'wikipedia' else None


def _not_an_adaptation(exp: NotAnAdaptation, where: str) -> ResponseType:
    """ 400 for an item that is no film or series: {msg, suggestions},
    the films and series based on it (its derivative works) for Lisää
    sovitus to offer. A failed read of them gives no suggestions. """
    suggestions: List[Dict[str, Any]] = []
    try:
        suggestions = read_derived(exp.derived) if exp.derived else []
    except AdaptationReadError as err:
        app.logger.warning(f'{where} suggestions: {err}')
    if exp.label and exp.qid:
        msg = f'{exp.label} ({exp.qid}) ei ole elokuva eikä sarja.'
        if suggestions:
            msg += ' Siihen perustuvat:'
    else:
        msg = str(exp)
    return ResponseType({'msg': msg, 'suggestions': suggestions},
                        HttpResponseCode.BAD_REQUEST.value)


def wikidata_adaptation(kind: OwnerKind, owner_id: int, qid_text: str,
                        save: bool,
                        readers: Optional[Readers] = None) -> ResponseType:
    """ Preview (save False) or add (save True) to a work or series the
    adaptation behind a Wikidata item or a Wikipedia article.

    Reads the item every time, so a save never trusts an earlier preview.
    The adaptation is the owner's existing one when its own Wikipedia,
    Wikidata, TMDb or IMDb link is already there; then only the missing
    links are added. The item's Finnish, else English, Wikipedia article
    is linked instead of the item (the item only when it has neither),
    and stored as a row so that the link counts as an adaptation link.
    Links are added with the source's own address; the owner gets the
    elokuva / tv-sarja tag if it has neither.
    """
    given = parse_adaptation_input(qid_text)
    if not given:
        return ResponseType('Anna Wikidata-tunniste (esim. Q114819) tai suomen- tai englanninkielinen '
                            'Wikipedia-osoite.', HttpResponseCode.BAD_REQUEST.value)
    spec = OWNER_SPECS[kind]
    session = new_session()
    owner = owner_object(session, kind, owner_id)
    if owner is None:
        return ResponseType(spec.not_found, HttpResponseCode.NOT_FOUND.value)
    where = f'wikidata_adaptation({kind} {owner_id}, {given["source_id"]})'
    try:
        data = (readers or default_readers())[given['source']](given['source_id'])
    except NotAnAdaptation as exp:
        return _not_an_adaptation(exp, where)
    except AdaptationReadError as exp:
        app.logger.warning(f'{where}: {exp}')
        return ResponseType('Wikidataa ei saatu luettua. Yritä myöhemmin uudelleen.', 502)
    qid = given['source_id'] if given['source'] == 'wikidata' else data.ext_ids.get('wikidata')
    if not qid:
        app.logger.warning(f'{where}: no item id')
        return ResponseType('Wikidataa ei saatu luettua. Yritä myöhemmin uudelleen.', 502)
    # the item's own article (fi, else en); a given article only if the item lists none
    article = data.ext_ids.get('wikipedia') or (given['source_id'] if given['source'] == 'wikipedia' else None)

    item: ParsedLink = {'source': 'wikidata', 'source_id': qid}
    wanted: List[ParsedLink] = [{'source': 'wikipedia', 'source_id': article} if article else item]
    if data.tmdb_id:
        wanted.append({'source': 'tmdb', 'source_id': data.tmdb_id})
    if data.imdb_id:
        wanted.append({'source': 'imdb', 'source_id': data.imdb_id})
    for source in ('elonet', 'archive'):
        if data.ext_ids.get(source):
            wanted.append({'source': source, 'source_id': data.ext_ids[source]})  # type: ignore[typeddict-item]
    # already there = shown by the owner: its own links and, for a work,
    # the lines it inherits from its series
    shown = owner_lines(session, kind, owner, private=True)
    present = {(p['source'], p['source_id'])
               for p, _ in _parsed_links(owner)} | {
                   _pair(x['url']) for ln in shown for x in ln['links']}
    keys = {(w['source'], w['source_id']) for w in wanted + [item]
            if w['source'] in ('wikipedia', 'wikidata', 'tmdb', 'imdb')}
    existing = bool(keys & present)
    # a film shown through the series is edited there: nothing to add
    # (a line with a via, also when the owner holds every link of it)
    match = next((ln for ln in shown if ln['_via'] is not None
                  and keys & {_pair(x['url']) for x in ln['links']}), None)
    inherited = match is not None
    to_add = [] if inherited else [
        w for w in wanted if (w['source'], w['source_id']) not in present]
    tag_names = {name: tag_id for tag_id, name in ADAPTATION_TAGS.items()}
    tag_to_add = None if _is_tagged(owner) or inherited else KIND_TAGS[data.kind]
    if tag_to_add not in tag_names:
        tag_to_add = None  # a database without the kuunnelma tag (migration 062)

    if save:
        try:
            old_links = links_old_value(owner.links)
            for w in to_add:
                session.add(_new_link(spec, owner_id, w))
            if tag_to_add:
                session.add(spec.tag_class(**{spec.fk: owner_id},
                                           tag_id=tag_names[tag_to_add]))
            # the item just read is stored as is: no second read, and a row read before 056 gets its ids
            _store(session, 'wikidata', qid, lambda _: data)
            if article:
                # the article's row makes its link an adaptation link
                by_article = dataclasses.replace(data, ext_ids={**data.ext_ids, 'wikidata': qid})
                _store(session, 'wikipedia', article, lambda _: by_article)
            session.flush()
            if to_add:
                log_changes(session, obj=owner, name_field=spec.name_field,
                            old_values={'Linkit': old_links})
            session.commit()
        except SQLAlchemyError as exp:
            session.rollback()
            app.logger.error(f'{where} save: {exp}')
            return ResponseType('Tallennus epäonnistui.', HttpResponseCode.INTERNAL_SERVER_ERROR.value)
        read_new_adaptations(owner_id, kind=kind, readers=readers)

    return ResponseType({
        'qid': qid, 'kind': data.kind, 'title_fi': data.title_fi, 'orig_title': data.orig_title,
        'series': data.series,
        'year_start': data.year_start, 'year_end': data.year_end, 'running': data.running,
        'directors': data.directors, 'channels': data.channels, 'existing': existing,
        'links_to_add': [{'source': w['source'], 'url': canonical_url(w)} for w in to_add],
        'tag_to_add': tag_to_add, 'saved': save,
        'inherited': inherited, 'via': match['_via'] if match else None,
    }, HttpResponseCode.OK.value)


# --- Muokkaa sovituksia: edit a work's adaptations (links and details typed by hand) ------------------------------

STALE = 'Sovitus on muuttunut, avaa lomake uudelleen.'
READABLE = ('tmdb', 'wikidata', 'wikipedia')


def _pair(url: str) -> Tuple[str, str]:
    """ (source, source_id) of a line's link (its address is canonical). """
    parsed = parse_adaptation_link(url)
    return (parsed['source'], parsed['source_id']) if parsed else ('', url)


def _showing_works(session: Any) -> Tuple[Dict[Tuple[str, str], Any],
                                          List[set]]:
    """ The adaptation rows, and for each work that shows adaptations (its
    own, as a tagged work, its series chain's or its stories') the
    (source, id) pairs its lines reach. A fixed number of queries: every
    series is loaded, so the works' chains need none, and the works'
    stories come with them. """
    series = session.query(Bookseries).options(
        selectinload(Bookseries.links), selectinload(Bookseries.tags)).all()
    tagged = [s for s in series if _is_tagged(s) and _parsed_links(s)]
    stories = [s for s in session.query(ShortStory).filter(
        ShortStory.tags.any(Tag.id.in_(list(ADAPTATION_TAGS)))).options(
            selectinload(ShortStory.links),
            selectinload(ShortStory.works)).all() if _parsed_links(s)]
    collections = {w.id for s in stories for w in s.works}
    children: Dict[Optional[int], List[int]] = {}
    for one in series:
        children.setdefault(one.parent_id, []).append(one.id)
    below: set = set()
    todo = [s.id for s in tagged]
    while todo:
        sid = todo.pop()
        if sid not in below:
            below.add(sid)
            todo += children.get(sid, [])
    works = session.query(Work).filter(
        Work.tags.any(Tag.id.in_(list(ADAPTATION_TAGS)))
        | Work.bookseries_id.in_(below)
        | Work.id.in_(collections)).options(
            selectinload(Work.links), selectinload(Work.tags),
            selectinload(Work.stories).selectinload(ShortStory.links),
            selectinload(Work.stories).selectinload(ShortStory.tags)).all()
    rows = _rows_for(session, [p for o in works + tagged + stories
                               for p in _parsed_links(o)])
    reached = [{pair for line in owner_lines(session, 'work', w, rows,
                                             private=True)
                for pair in line['_srcs']} for w in works]
    return rows, reached


def _edit_lines(session: Any, kind: OwnerKind,
                obj: Any) -> List[Dict[str, Any]]:
    """ The owner's lines with what the edit form needs: the source's
    values, the overrides of the line's own row, how many works show the
    adaptation through that row, and for each link whether it is
    `inherited` (a series or story of a work holds it, also when the work
    holds it too) and whether it is the owner's `own`. """
    lines = owner_lines(session, kind, obj, private=True)
    if not lines:
        return []
    own = _owner(kind, obj)
    rows, reached = _showing_works(session)
    result = []
    for line in lines:
        target = _key_pair(line['key'])
        row = rows.get(target)
        result.append({
            **{k: v for k, v in line.items() if not k.startswith('_')},
            'links': [{'source': x['source'], 'url': x['url'],
                       'inherited': any(o != own for o in x['_owners']),
                       'own': own in x['_owners']}
                      for x in line['links']],
            'via': line['_via'],
            'source_data': line['_source'],
            'overrides': dict(row.overrides or {}) if row is not None
            else {},
            'work_count': max(1, sum(target in pairs for pairs in reached))})
    return result


def adaptations_edit(kind: OwnerKind, owner_id: int) -> ResponseType:
    """ GET data of the Muokkaa sovituksia form. """
    session = new_session()
    obj = owner_object(session, kind, owner_id)
    if obj is None:
        return ResponseType(OWNER_SPECS[kind].not_found,
                            HttpResponseCode.NOT_FOUND.value)
    return ResponseType(_edit_lines(session, kind, obj),
                        HttpResponseCode.OK.value)


def _clean_overrides(raw: Any) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """ The overrides as stored, or the reason they are refused (naming the field). """
    if not isinstance(raw, dict):
        return None, 'Virheelliset tiedot (overrides).'
    out: Dict[str, Any] = {}
    for field, value in raw.items():
        bad = f'Virheellinen kenttä {field}.'
        if field not in OVERRIDE_FIELDS:
            return None, f'Tuntematon kenttä {field}.'
        if field == 'kind':
            if value not in ('film', 'tv', 'ep', 'rad', None):
                return None, bad
        elif field in ('title_fi', 'orig_title', 'series'):
            if value is not None and not isinstance(value, str):
                return None, bad
            value = (value or '').strip() or None
        elif field in ('directors', 'channels'):
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                return None, bad
            value = [v.strip() for v in value if v.strip()]
        elif field in ('year_start', 'year_end'):
            if value is not None and (isinstance(value, bool) or not isinstance(value, int)
                                      or not 1870 <= value <= 2100):
                return None, bad
        elif not isinstance(value, bool):  # running
            return None, bad
        out[field] = value
    return out, None


def _link_urls(owner: Any) -> List[Tuple[Any, Optional[str]]]:
    """ Each of the owner's links with its canonical adaptation address
    (None for other links). """
    result = []
    for link in owner.links:
        parsed = parse_adaptation_link(link.link)
        result.append((link, canonical_url(parsed) if parsed else None))
    return result


def _refusal(owner: Optional[Owner]) -> ResponseType:
    kind = owner['kind'] if owner else 'bookseries'
    return ResponseType(INHERITED_REFUSALS[kind],
                        HttpResponseCode.BAD_REQUEST.value)


# Which line keeps its key when an admin joins lines by hand: the order lines are built in.
JOIN_ORDER = ('tmdb', 'wikipedia', 'wikidata', 'imdb', 'elonet', 'archive')


def _line_ids(session: Any, line: Dict[str, Any]) -> Dict[str, set]:
    """ The ids a line is known by, per source: its links' and the TMDb and IMDb ids its rows name. """
    ids: Dict[str, set] = {}
    for source, sid in line['_srcs']:
        ids.setdefault(source, set()).add(sid)
        row = session.query(Adaptation).filter_by(source=source, source_id=sid).first()
        if row is not None and row.imdb_id:
            ids.setdefault('imdb', set()).add(row.imdb_id)
        if row is not None and row.tmdb_id:
            ids.setdefault('tmdb', set()).add(row.tmdb_id)
    return ids


def _contradicts(a: Dict[str, set], b: Dict[str, set]) -> bool:
    """ Two lines name different items of the same source (another IMDb title, another TMDb film or
    Wikidata item): they are different adaptations. """
    return any(a[s] and b.get(s) and not a[s] & b[s] for s in a)


def _join_card(session: Any, kind: OwnerKind, obj: Any, urls: set) -> Optional[Dict[str, Any]]:
    """ The line of one card's links. Links the sources do not tie together (no shared IMDb or TMDb id) would
    stand as lines of their own: unless they name different items of the same source, they are joined by hand
    (adaptation.joined_to) into the line built first (JOIN_ORDER), whose own row is freed of any earlier join.
    None when the links make no line. """
    lines = [ln for ln in owner_lines(session, kind, obj, private=True)
             if any(x['url'] in urls for x in ln['links'])]
    if len(lines) <= 1:
        return lines[0] if lines else None
    lines.sort(key=lambda ln: JOIN_ORDER.index(_key_pair(ln['key'])[0]))
    main = lines[0]
    main_ids = _line_ids(session, main)
    joining = [main] + [ln for ln in lines[1:] if not _contradicts(main_ids, _line_ids(session, ln))]
    if len(joining) == 1:
        return main
    for line in joining:
        source, sid = _key_pair(line['key'])
        row = session.query(Adaptation).filter_by(source=source, source_id=sid).first()
        if row is None:
            # an IMDb, Elonet or IA link is never read: its row only holds the join
            row = Adaptation(source=source, source_id=sid)
            session.add(row)
        row.joined_to = None if line is main else main['key']
    session.flush()
    return next((ln for ln in owner_lines(session, kind, obj, private=True) if ln['key'] == main['key']), None)


def save_adaptation(kind: OwnerKind, owner_id: int, body: Dict[str, Any],
                    readers: Optional[Readers] = None) -> ResponseType:
    """ Saves one line of the form: its links (replacing the owner's own
    links of the line; key None adds a new line) and its overrides (the
    complete set, on the line's own row; other rows of the line lose
    theirs, so nothing hidden keeps applying). A new Wikipedia article
    must be a film or series. An owner without the elokuva / tv-sarja /
    kuunnelma tag may add a new line: the tag of its type (the Tyyppi
    typed, else the source's) is added; a line of no known type is
    refused.

    On a work, the links it inherits (from its series or a story) stay
    as they are: an unchanged one in the body is ignored, a dropped one
    is refused (a link the work holds too may be dropped: that removes
    the work's copy), and so are changed overrides when the line, before
    or after the save, has a via (it holds a series' or story's link,
    also one the work holds too); those are edited on the via's page,
    and such a save writes no overrides. """
    key, links_in = body.get('key'), body.get('links')
    if key is not None and not isinstance(key, str):
        return ResponseType('Virheellinen sovitus.', HttpResponseCode.BAD_REQUEST.value)
    if not isinstance(links_in, list) or not links_in or not all(isinstance(u, str) for u in links_in):
        return ResponseType('Sovituksella pitää olla vähintään yksi linkki.', HttpResponseCode.BAD_REQUEST.value)
    new: Dict[str, ParsedLink] = {}
    for url in links_in:
        parsed = parse_adaptation_link(url)
        if not parsed:
            return ResponseType(f'Ei sovituslinkki: {url} (TMDb, Wikipedia, Wikidata, IMDb, Elonet tai '
                                'Internet Archive).', HttpResponseCode.BAD_REQUEST.value)
        new.setdefault(canonical_url(parsed), parsed)
    overrides, error = _clean_overrides(body.get('overrides', {}))
    if overrides is None:
        return ResponseType(error, HttpResponseCode.BAD_REQUEST.value)
    readers = readers or default_readers()
    spec = OWNER_SPECS[kind]
    session = new_session()
    obj = owner_object(session, kind, owner_id)
    if obj is None:
        return ResponseType(spec.not_found, HttpResponseCode.NOT_FOUND.value)
    own = _owner(kind, obj)
    old_urls: set = set()
    # url -> its owner, for the line's links that are not the owner's own
    inherited: Dict[str, Owner] = {}
    shown_overrides: Dict[str, Any] = {}
    # the via of the line as it was: its details are edited there
    via_before: Optional[Owner] = None
    shown = owner_lines(session, kind, obj, private=True)
    if key is not None:
        line = next((ln for ln in shown if ln['key'] == key), None)
        if line is None:
            return ResponseType(STALE, HttpResponseCode.CONFLICT.value)
        for x in line['links']:
            if own in x['_owners']:
                old_urls.add(x['url'])
            else:
                inherited[x['url']] = x['_owners'][0]
        via_before = line['_via']
        dropped = [o for url, o in inherited.items() if url not in new]
        if dropped:
            return _refusal(dropped[0])
        # the overrides the form showed: those of the line as it was
        # (a save may move the line to another row)
        before = session.query(Adaptation).filter_by(
            source=_key_pair(key)[0], source_id=_key_pair(key)[1]).first()
        shown_overrides = dict(before.overrides or {}) if before else {}
    else:
        # a new line's link already shown through the series stays there
        inherited = {x['url']: x['_owners'][0] for ln in shown
                     for x in ln['links']
                     if own not in x['_owners'] and x['url'] in new}
    # an owner without adaptations gets its first by link too: the tag of the line's type is added with it
    untagged = not _is_tagged(obj)
    if untagged and key is not None:
        return ResponseType(spec.no_tag, HttpResponseCode.BAD_REQUEST.value)
    tag_names = {name: tag_id for tag_id, name in ADAPTATION_TAGS.items()}
    wanted = set(new)
    for url in inherited:
        del new[url]
    where = f'save_adaptation({kind} {owner_id})'
    try:
        # a new article must be a film or series before anything is saved
        for url, parsed in new.items():
            if parsed['source'] != 'wikipedia' or url in old_urls:
                continue
            row = session.query(Adaptation).filter_by(source='wikipedia', source_id=parsed['source_id']).first()
            if row is not None and row.kind is not None and not (row.error or '').startswith(NOT_AN_ADAPTATION):
                continue
            try:
                data = readers['wikipedia'](parsed['source_id'])
            except NotAnAdaptation as exp:
                session.rollback()
                return ResponseType(str(exp), HttpResponseCode.BAD_REQUEST.value)
            except AdaptationReadError as exp:
                session.rollback()
                app.logger.warning(f'{where}: {exp}')
                return ResponseType('Wikipediaa ei saatu luettua. Yritä myöhemmin uudelleen.', 502)
            _store(session, 'wikipedia', parsed['source_id'], lambda _, d=data: d)

        old_links = links_old_value(obj.links)
        removed = old_urls - set(new)
        links_changed = False
        for link, url in _link_urls(obj):
            if url in removed:
                session.delete(link)
                links_changed = True
        present = {url for _, url in _link_urls(obj)
                   if url and url not in removed}
        for url, parsed in new.items():
            if url not in present:
                session.add(_new_link(spec, owner_id, parsed))
                links_changed = True
        session.flush()
        session.expire(obj, ['links'])
        # new items are read now, so the line and its own row are known
        known = {(r.source, r.source_id) for r in session.query(Adaptation.source, Adaptation.source_id)}
        for parsed in new.values():
            if parsed['source'] in ('tmdb', 'wikidata') and (parsed['source'], parsed['source_id']) not in known:
                _store(session, parsed['source'], parsed['source_id'], readers[parsed['source']])
        session.flush()

        new_tag = None
        if untagged:
            # elokuva until the line's type is known: an untagged owner shows no lines
            new_tag = spec.tag_class(**{spec.fk: owner_id}, tag_id=tag_names['elokuva'])
            session.add(new_tag)
            session.flush()
            session.expire(obj, ['tags'])
        line = _join_card(session, kind, obj, set(new) | wanted)
        if line is not None and new_tag is not None:
            line_kind = overrides.get('kind') or line['kind']
            if line_kind is None:
                session.rollback()
                return ResponseType('Valitse sovitukselle tyyppi: linkistä ei selviä, onko se elokuva, tv-sarja, '
                                    'tv-sarjan jakso vai kuunnelma.', HttpResponseCode.BAD_REQUEST.value)
            if KIND_TAGS[line_kind] not in tag_names:
                session.rollback()
                return ResponseType(spec.no_tag, HttpResponseCode.BAD_REQUEST.value)
            new_tag.tag_id = tag_names[KIND_TAGS[line_kind]]
            session.flush()
        if line is None:
            session.rollback()
            return ResponseType('Linkeistä ei syntynyt sovitusta (Wikidata-kohde ei ole elokuva eikä sarja).',
                                HttpResponseCode.BAD_REQUEST.value)
        target = _key_pair(line['key'])
        rows = {(r.source, r.source_id): r for r in session.query(Adaptation).filter(
            tuple_(Adaptation.source, Adaptation.source_id).in_(line['_srcs'] + [target]))}
        in_effect = {f: line[f] for f in line['overridden']}
        via = via_before or line['_via']
        if via is not None:
            # details of a line holding a series' or story's link (also
            # one the owner holds too) are edited on that owner's page:
            # the overrides must come back unchanged and no row's are
            # written (a new line joining such a line may leave them out)
            if key is not None:
                stored = shown_overrides
            else:
                stored = dict(rows[target].overrides or {}) \
                    if target in rows else {}
            if overrides != stored and (key is not None or overrides):
                session.rollback()
                return _refusal(via)
        else:
            for pair, row in rows.items():
                if pair != target and row.overrides:
                    row.overrides = {}
            if target not in rows:
                if target[0] in READABLE:
                    _store(session, target[0], target[1], readers[target[0]])
                    session.flush()
                    rows[target] = session.query(Adaptation).filter_by(
                        source=target[0], source_id=target[1]).one()
                else:
                    # an IMDb, Elonet or IA link is never read: the row
                    # only holds the overrides
                    rows[target] = Adaptation(source=target[0],
                                              source_id=target[1])
                    session.add(rows[target])
            rows[target].overrides = dict(overrides)
            session.flush()
            if in_effect != overrides:
                title = line['_source']['title_fi'] \
                    or line['_source']['orig_title'] or line['key']
                change = json.dumps(in_effect, ensure_ascii=False)
                log_changes(session, obj=obj, name_field=spec.name_field,
                            old_values={'Sovitus': f'{title}: {change}'})
        if links_changed:
            log_changes(session, obj=obj, name_field=spec.name_field,
                        old_values={'Linkit': old_links})
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'{where}: {exp}')
        return ResponseType('Tallennus epäonnistui.', HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType(_edit_lines(session, kind, obj),
                        HttpResponseCode.OK.value)


def remove_adaptation(kind: OwnerKind, owner_id: int,
                      body: Dict[str, Any]) -> ResponseType:
    """ Removes the owner's own links of one line (every stored variant of
    each address); a work's inherited links stay, and a line with none of
    the owner's own is stale (409). The shared rows and their overrides
    stay. remove_tag removes elokuva / tv-sarja when the owner has no own
    line left. """
    key = body.get('key')
    spec = OWNER_SPECS[kind]
    session = new_session()
    obj = owner_object(session, kind, owner_id)
    if obj is None:
        return ResponseType(spec.not_found, HttpResponseCode.NOT_FOUND.value)
    own = _owner(kind, obj)
    line = next((ln for ln in owner_lines(session, kind, obj, private=True)
                 if ln['key'] == key), None)
    urls = {x['url'] for x in line['links'] if own in x['_owners']} \
        if line else set()
    if not urls:
        return ResponseType(STALE, HttpResponseCode.CONFLICT.value)
    try:
        old_links = links_old_value(obj.links)
        for link, url in _link_urls(obj):
            if url in urls:
                session.delete(link)
        session.flush()
        session.expire(obj, ['links'])
        log_changes(session, obj=obj, name_field=spec.name_field,
                    old_values={'Linkit': old_links})
        if body.get('remove_tag') is True and not owner_lines(
                session, kind, obj, inherited=False):
            fk = getattr(spec.tag_class, spec.fk)
            for tag in session.query(spec.tag_class).filter(
                    fk == owner_id,
                    spec.tag_class.tag_id.in_(list(ADAPTATION_TAGS))).all():
                session.delete(tag)
                log_tag_change(session, obj, tag.tag_id, False,
                               name_field=spec.name_field)
        session.commit()
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error(f'remove_adaptation({kind} {owner_id}): {exp}')
        return ResponseType('Poisto epäonnistui.', HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    session.expire(obj)
    return ResponseType(_edit_lines(session, kind, obj),
                        HttpResponseCode.OK.value)


# --- One-off: adaptations' Wikidata links become Wikipedia links (scripts/convert_wikidata_adaptation_links.py) ---

_ROW_FIELDS = ('kind', 'orig_title', 'title_fi', 'series', 'year_start', 'year_end', 'running', 'directors', 'channels',
               'imdb_id', 'tmdb_id', 'fetched_at', 'error')


def convert_wikidata_links(session: Any, apply: bool, user_id: Optional[int] = None,
                           articles_of: Callable[[List[str]], Dict[str, Optional[str]]] = wikipedia_articles,
                           out: Optional[Callable[[str], None]] = None) -> List[str]:
    """ Swaps each Wikidata link of a film or series (book items untouched) for the item's Finnish,
    else English, Wikipedia article; deletes it when the work already has that article. The article
    gets a row copied from the item's (no read) with the item's overrides moved to it, and each work's
    history a 'Linkit' row in user_id's name. The article comes from the item's row when stored, else
    from one batched sitelinks lookup (articles_of) for all the other items. apply False changes
    nothing; a second run finds nothing to do. One report line per link: converted / removed / kept
    (no article) / failed; each also goes to `out` as it is found. """
    if apply and not user_id:
        raise ValueError('--apply needs the admin user id for the history rows')
    items = {r.source_id: r for r in session.query(Adaptation).filter(Adaptation.source == 'wikidata')
             if r.kind is not None and not (r.error or '').startswith(NOT_AN_ADAPTATION)}
    report: List[str] = []

    def say(line: str) -> None:
        report.append(line)
        if out:
            out(line)

    works = session.query(Work).filter(Work.links.any(WorkLink.link.ilike('%wikidata.org%'))).options(
        selectinload(Work.links)).order_by(Work.id).all()
    linked = {p['source_id'] for w in works for p in (parse_adaptation_link(x.link) for x in w.links)
              if p and p['source'] == 'wikidata' and p['source_id'] in items}
    articles: Dict[str, Optional[str]] = {q: items[q].ext_ids['wikipedia'] for q in linked
                                          if (items[q].ext_ids or {}).get('wikipedia')}
    lookup_error = None
    try:
        articles.update(articles_of(sorted(linked - set(articles))) if linked - set(articles) else {})
    except AdaptationReadError as exp:
        lookup_error = str(exp)
    for work in works:
        old_links = links_old_value(work.links)
        changed = False
        for link in list(work.links):
            parsed = parse_adaptation_link(link.link)
            if not parsed or parsed['source'] != 'wikidata' or parsed['source_id'] not in items:
                continue
            qid = parsed['source_id']
            item = items[qid]
            if qid not in articles:
                say(f'failed {work.id} {work.title}: {qid}: {lookup_error or "not in the lookup answer"}')
                continue
            article = articles[qid]
            if not article:
                say(f'kept {work.id} {work.title}: {qid} has no Finnish or English article')
                continue
            url = canonical_url({'source': 'wikipedia', 'source_id': article})
            duplicate = any(url == u for other, u in _link_urls(work)
                            if other is not link)
            say(f"{'removed' if duplicate else 'converted'} {work.id} {work.title}: {link.link} -> {url}")
            if not apply:
                continue
            if duplicate:
                session.delete(link)
            else:
                link.link, link.description = url, LINK_DESCRIPTIONS['wikipedia']
            changed = True
            row = session.query(Adaptation).filter_by(source='wikipedia', source_id=article).first()
            if row is None:
                row = Adaptation(source='wikipedia', source_id=article,
                                 **{f: getattr(item, f) for f in _ROW_FIELDS},
                                 ext_ids={**(item.ext_ids or {}), 'wikidata': qid, 'wikipedia': article})
                session.add(row)
            if item.overrides:
                row.overrides = {**(row.overrides or {}), **item.overrides}
                item.overrides = {}
        if changed:
            session.add(Log(table_name='Teos', field_name='Linkit', table_id=work.id, object_name=work.title[:200],
                            action='Päivitys', user_id=user_id, old_value=old_links[:499],
                            date=datetime.datetime.now(datetime.timezone.utc)))
            session.flush()
    if apply:
        session.commit()
    return report
