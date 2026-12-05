"""The daily adaptations job (scripts/adaptations_refresh.py): which rows it
re-reads. Rows are created in the test database and removed afterwards.
Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.
"""

import datetime

import pytest

from app.impl_adaptations import due_for_refresh
from app.orm_decl import Adaptation
from app.route_helpers import new_session

NOW = datetime.datetime(2026, 12, 5, 12, 0)
PREFIX = 'zz-refresh-test/'


@pytest.fixture
def session():
    s = new_session()
    yield s
    s.rollback()
    s.query(Adaptation).filter(Adaptation.source_id.like(PREFIX + '%')).delete(
        synchronize_session=False)
    s.commit()


def _row(session, name, **fields):
    row = Adaptation(source='tmdb', source_id=PREFIX + name, kind='tv', orig_title=name, **fields)
    session.add(row)
    session.commit()
    return row


def _due(session):
    return {r.source_id[len(PREFIX):] for r in due_for_refresh(session, NOW)
            if r.source_id.startswith(PREFIX)}


def test_due_running_series_after_30_days(session):
    _row(session, 'old', running=True, fetched_at=NOW - datetime.timedelta(days=31))
    _row(session, 'recent', running=True, fetched_at=NOW - datetime.timedelta(days=29))
    assert _due(session) == {'old'}


def test_due_failed_read(session):
    _row(session, 'failed', error='timeout', fetched_at=NOW - datetime.timedelta(hours=1))
    assert _due(session) == {'failed'}


def test_rejected_wikidata_rechecked_monthly(session):
    # the accepted classes may grow: a rejection is checked again after 30 days
    _row(session, 'book-recent', error='ei elokuva eikä sarja: Q1', fetched_at=NOW - datetime.timedelta(days=5))
    _row(session, 'book-old', error='ei elokuva eikä sarja: Q2', fetched_at=NOW - datetime.timedelta(days=31))
    assert _due(session) == {'book-old'}


def test_wikidata_row_read_before_056_due_once(session):
    old = Adaptation(source='wikidata', source_id=PREFIX + 'Q1', kind='film', orig_title='x', ext_ids={},
                     fetched_at=NOW - datetime.timedelta(days=1))
    new = Adaptation(source='wikidata', source_id=PREFIX + 'Q2', kind='film', orig_title='y',
                     ext_ids={'_v': '1'}, fetched_at=NOW - datetime.timedelta(days=1))
    session.add_all([old, new])
    session.commit()
    assert _due(session) == {'Q1'}


def test_ended_series_not_due(session):
    _row(session, 'ended', running=False, year_end=2019,
         fetched_at=NOW - datetime.timedelta(days=400))
    assert _due(session) == set()


def test_unread_links_of_tagged_works(session):
    # work 2949 is tagged elokuva in the dump; 4470 too, 1 is not
    from app.impl_adaptations import unread_links
    from app.orm_decl import WorkLink
    links = [WorkLink(work_id=2949, link='https://www.themoviedb.org/movie/99999901'),
             WorkLink(work_id=1, link='https://www.themoviedb.org/movie/99999902'),
             WorkLink(work_id=2949, link='https://www.imdb.com/title/tt9999990/')]
    session.add_all(links)
    session.commit()
    try:
        found = unread_links(session)
        assert ('tmdb', 'movie/99999901') in found
        assert ('tmdb', 'movie/99999902') not in found
        assert not any(source == 'imdb' for source, _ in found)
    finally:
        for link in links:
            session.delete(link)
        session.commit()


def test_refresh_reads_due_rows_and_reports(session):
    from app.adaptation_sources import AdaptationData
    from app.impl_adaptations import refresh
    _row(session, 'running', running=True, fetched_at=NOW - datetime.timedelta(days=40))
    ended = AdaptationData(kind='tv', orig_title='Ended now', title_fi=None, year_start=2020,
                           year_end=2026, running=False, channels=['Yle TV2'])
    calls = []

    def tmdb(sid):
        calls.append(sid)
        return ended
    report = refresh(session, NOW, {'tmdb': tmdb, 'wikidata': tmdb})
    assert PREFIX + 'running' in calls
    row = session.query(Adaptation).filter_by(source_id=PREFIX + 'running').one()
    assert (row.running, row.year_end, row.channels) == (False, 2026, ['Yle TV2'])
    assert any(line.endswith(f'tmdb:{PREFIX}running: Ended now 2020–2026') for line in report)


def test_refresh_survives_an_unexpected_error(session):
    from app.adaptation_sources import AdaptationData
    from app.impl_adaptations import refresh
    _row(session, 'a-broken', error='timeout', fetched_at=NOW)
    _row(session, 'b-fine', error='timeout', fetched_at=NOW)
    fine = AdaptationData(kind='tv', orig_title='Fine', title_fi=None, year_start=2020,
                          year_end=2021, running=False)

    def tmdb(sid):
        if sid.endswith('a-broken'):
            raise ValueError('unexpected shape')
        return fine
    report = refresh(session, NOW, {'tmdb': tmdb, 'wikidata': tmdb})
    assert any(l.startswith(f'failed tmdb:{PREFIX}a-broken') for l in report)
    assert session.query(Adaptation).filter_by(source_id=PREFIX + 'b-fine').one().error is None
