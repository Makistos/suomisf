""" Sovitukset: films and TV series connected to works.

A work tagged with one of ADAPTATION_TAGS that has TMDb, Wikidata or IMDb
links is listed. TMDb and Wikidata items are read once into the adaptation
table, right after an admin's save makes a work tagged and linked
(read_new_adaptations); running series and failed reads are refreshed by
scripts/adaptations_refresh.py. IMDb is never read: its links are only
shown. Which works and links are listed is worked out from the current tags
and links on every request. Design: suomisf-ui
docs/ui-redesign/pages/sovitukset.md.
"""

import datetime
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy import text, tuple_
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError

from app import app
from app.adaptation_links import ParsedLink, canonical_url, parse_adaptation_link
from app.adaptation_sources import (NOT_AN_ADAPTATION, AdaptationData,
                                    AdaptationReadError, read_tmdb,
                                    read_wikidata)
from app.impl import ResponseType
from app.orm_decl import Adaptation, Tag, Work
from app.route_helpers import new_session
from app.thumbnails import thumb_src
from app.types import HttpResponseCode

# Tag id -> the kind of connection; plays and musicals join here later.
ADAPTATION_TAGS: Dict[int, str] = {401: 'elokuva', 424: 'tv-sarja'}

Readers = Dict[str, Callable[[str], AdaptationData]]


def default_readers() -> Readers:
    """ The real readers; tests replace this function. """
    key = os.environ.get('TMDB_API_KEY', '')
    return {'tmdb': lambda sid: read_tmdb(sid, api_key=key),
            'wikidata': read_wikidata}


def _is_tagged(work: Any) -> bool:
    return any(t.id in ADAPTATION_TAGS for t in work.tags)


def _parsed_links(work: Any) -> List[Tuple[ParsedLink, str]]:
    """ The work's adaptation links with the source's own address for each. """
    found = []
    for link in work.links:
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
        for field in ('kind', 'orig_title', 'title_fi', 'year_start', 'year_end', 'running',
                      'directors', 'channels', 'imdb_id', 'tmdb_id', 'ext_ids'):
            setattr(row, field, getattr(data, field))
        row.error = None
    row.fetched_at = datetime.datetime.now()


def read_source_item(session: Any, source: str, source_id: str, readers: Optional[Readers] = None) -> None:
    """ Reads (or re-reads) one TMDb or Wikidata item into its row and commits. """
    _store(session, source, source_id, (readers or default_readers())[source])
    session.commit()


def read_new_adaptations(work_id: int, *, readers: Optional[Readers] = None) -> None:
    """ Reads the work's TMDb and Wikidata links that have no row yet, if it is tagged.

    Called after a work or its tags are saved; never raises, so the save
    stands whatever the sources do.
    """
    try:
        session = new_session()
        work = session.get(Work, work_id)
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
        app.logger.error(f'read_new_adaptations({work_id}): {exp}')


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
        | (Adaptation.error.startswith(NOT_AN_ADAPTATION) & old)).all()
    return rows


def unread_links(session: Any) -> List[Tuple[str, str]]:
    """ TMDb and Wikidata items linked from tagged works that have no row yet. """
    known = {(r.source, r.source_id) for r in session.query(Adaptation.source, Adaptation.source_id)}
    works = session.query(Work).filter(Work.tags.any(Tag.id.in_(list(ADAPTATION_TAGS)))).all()
    found = [(p['source'], p['source_id']) for w in works for p, _ in _parsed_links(w)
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
    return {'key': key, 'kind': kind, 'title_fi': None, 'orig_title': None, 'year_start': None,
            'year_end': None, 'running': False, 'directors': [], 'channels': [], 'links': [],
            'read': False, 'tmdb_data': False, '_imdb': None, '_ext': {}}


def _fill(line: Dict[str, Any], row: Any) -> None:
    for field in ('kind', 'title_fi', 'orig_title', 'year_start', 'year_end', 'running'):
        line[field] = getattr(row, field)
    line['directors'] = list(row.directors or [])
    line['channels'] = list(row.channels or [])
    line['_imdb'] = row.imdb_id
    line['_ext'] = {**line['_ext'], **(row.ext_ids or {})}
    line['read'] = True


def _add_link(line: Dict[str, Any], source: str, url: str) -> None:
    if all(l['url'] != url for l in line['links']):
        line['links'].append({'source': source, 'url': url})


def _lines(links: List[Tuple[ParsedLink, str]], rows: Dict[Tuple[str, str], Any]) -> List[Dict[str, Any]]:
    """ One line per adaptation (spec point 7): TMDb first, then Wikidata, then IMDb links join by IMDb id. """
    lines: Dict[str, Dict[str, Any]] = {}
    by_imdb = lambda imdb: next((l for l in lines.values() if imdb and l['_imdb'] == imdb), None)
    by_ext = lambda source, sid: next((l for l in lines.values() if l['_ext'].get(source) == sid), None)
    for source in ('tmdb', 'wikidata', 'imdb', 'elonet', 'archive'):
        for parsed, url in links:
            if parsed['source'] != source:
                continue
            sid = parsed['source_id']
            key = f'{source}:{sid}'
            if key in lines:
                _add_link(lines[key], source, url)
                continue
            if source in ('imdb', 'elonet', 'archive'):
                # links that are never read: they join the line that knows their id, else stand alone
                target = by_imdb(sid) if source == 'imdb' else by_ext(source, sid)
                if target:
                    _add_link(target, source, url)
                else:
                    lines[key] = _line(key)
                    _add_link(lines[key], source, url)
                continue
            row = rows.get((source, sid))
            if source == 'wikidata' and row is not None and (row.error or '').startswith(NOT_AN_ADAPTATION):
                continue
            # a row with data stays usable when a later re-read failed: the details shown stay
            usable = row is not None and row.kind is not None
            if source == 'wikidata' and usable:
                target = by_imdb(row.imdb_id) or lines.get(f'tmdb:{row.tmdb_id}')
                if target:
                    _add_link(target, source, url)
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
            _add_link(line, source, url)
            lines[key] = line
    result = sorted(lines.values(), key=lambda l: (l['year_start'] is None, l['year_start'] or 0))
    for line in result:
        del line['_imdb']
        del line['_ext']
    return result


def _rows_for(session: Any, links: List[Tuple[ParsedLink, str]]) -> Dict[Tuple[str, str], Any]:
    pairs = list({(p['source'], p['source_id']) for p, _ in links if p['source'] in ('tmdb', 'wikidata')})
    if not pairs:
        return {}
    return {(r.source, r.source_id): r for r in session.query(Adaptation).filter(
        tuple_(Adaptation.source, Adaptation.source_id).in_(pairs))}


def work_adaptation_lines(session: Any, work: Any,
                          rows: Optional[Dict[Tuple[str, str], Any]] = None) -> List[Dict[str, Any]]:
    """ The work's adaptation lines; none for a work without an adaptation tag.
    `rows`: the adaptation rows already loaded for a listing (else they are queried). """
    if not _is_tagged(work):
        return []
    links = _parsed_links(work)
    return _lines(links, _rows_for(session, links) if rows is None else rows)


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


def adaptation_listing() -> ResponseType:
    """ Every tagged work with adaptation lines, for the Sovitukset page. """
    session = new_session()
    try:
        # links, tags, genres and series in one query each, the rows in one: a fixed number of
        # queries however many works there are
        works = session.query(Work).filter(Work.tags.any(Tag.id.in_(list(ADAPTATION_TAGS)))).options(
            selectinload(Work.links), selectinload(Work.tags), selectinload(Work.genres),
            selectinload(Work.bookseries)).all()
        works = [w for w in works if _parsed_links(w)]
        rows = _rows_for(session, [p for w in works for p in _parsed_links(w)])
        covers = _covers(session, works)
        result = []
        for work in works:
            lines = work_adaptation_lines(session, work, rows)
            if not lines:
                continue
            src = covers.get(work.id)
            result.append({
                'id': work.id, 'title': work.title, 'pubyear': work.pubyear,
                'author_str': work.author_str,
                'genres': [{'abbr': g.abbr, 'name': g.name} for g in work.genres],
                'bookseries': ({'id': work.bookseries.id, 'name': work.bookseries.name}
                               if work.bookseries else None),
                'cover': {'image_src': src, 'thumb_src': thumb_src(src)} if src else None,
                'lines': lines,
            })
    except SQLAlchemyError as exp:
        app.logger.error(f'adaptation_listing: {exp}')
        return ResponseType('adaptation_listing: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    return ResponseType(result, HttpResponseCode.OK.value)


def work_adaptations(work_id: int) -> ResponseType:
    """ One work's adaptation lines, for its page. """
    session = new_session()
    try:
        work = session.get(Work, work_id)
        if work is None:
            return ResponseType('Teosta ei löydy.', HttpResponseCode.NOT_FOUND.value)
        return ResponseType(work_adaptation_lines(session, work), HttpResponseCode.OK.value)
    except SQLAlchemyError as exp:
        app.logger.error(f'work_adaptations({work_id}): {exp}')
        return ResponseType('work_adaptations: Tietokantavirhe.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
