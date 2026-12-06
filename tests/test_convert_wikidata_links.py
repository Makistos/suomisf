"""Converting adaptations' Wikidata links to Wikipedia links
(scripts/convert_wikidata_adaptation_links.py, impl_adaptations.convert_wikidata_links).

Links and rows are created on work 2949 (tagged elokuva) in the test database
and removed afterwards; the Wikidata reads are stand-ins.
Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md, "Wikipedia links and
Muokkaa sovituksia".
"""

import pytest

from app.adaptation_sources import AdaptationData, AdaptationReadError
from app.impl_adaptations import convert_wikidata_links, work_adaptation_lines
from app.orm_decl import Adaptation, Log, User, Work, WorkLink
from app.route_helpers import new_session

WORK = 2949
DUNE_QID, NOVEL_QID = 'Q114819', 'Q190192'
DUNE_WIKIDATA = 'https://www.wikidata.org/wiki/Q114819'
NOVEL_WIKIDATA = 'https://www.wikidata.org/wiki/Q190192'
DUNE_ARTICLE = 'fi:Dyyni_(vuoden_1984_elokuva)'
DUNE_WIKIPEDIA = 'https://fi.wikipedia.org/wiki/Dyyni_(vuoden_1984_elokuva)'
DUNE = AdaptationData(kind='film', orig_title='Dune', title_fi='Dyyni', year_start=1984, year_end=None,
                      running=False, directors=['David Lynch'], imdb_id='tt0087182',
                      ext_ids={'_v': '1', 'wikipedia': DUNE_ARTICLE})


class Reads:
    """ A stand-in for wikipedia_articles (the batched sitelinks lookup) that records each batch. """

    def __init__(self, result=DUNE_ARTICLE):
        self.calls = []
        self.result = result

    def __call__(self, qids):
        self.calls.append(list(qids))
        if isinstance(self.result, Exception):
            raise self.result
        return dict.fromkeys(qids, self.result)


@pytest.fixture
def db():
    session = new_session()
    before = {x.id for x in session.query(WorkLink).filter(WorkLink.work_id == WORK)}
    last_log = session.query(Log.id).order_by(Log.id.desc()).limit(1).scalar() or 0
    yield session
    session.rollback()
    session.query(WorkLink).filter(WorkLink.work_id == WORK, WorkLink.id.notin_(before)).delete(
        synchronize_session=False)
    session.query(Adaptation).filter(Adaptation.source_id.in_([DUNE_QID, NOVEL_QID, DUNE_ARTICLE])).delete(
        synchronize_session=False)
    session.query(Log).filter(Log.id > last_log, Log.table_id == WORK).delete(synchronize_session=False)
    session.commit()


def _admin_id(session):
    return session.query(User.id).filter(User.name == 'Test Admin').scalar()


def _link(session, url, description='Wikidata'):
    session.add(WorkLink(work_id=WORK, link=url, description=description))
    session.commit()


def _row(session, qid, data=DUNE, error=None, ext_ids=None, overrides=None):
    session.add(Adaptation(source='wikidata', source_id=qid, kind=None if error else data.kind,
                           orig_title=data.orig_title, title_fi=data.title_fi, year_start=data.year_start,
                           directors=data.directors, imdb_id=data.imdb_id, error=error,
                           ext_ids=ext_ids if ext_ids is not None else {'_v': '1'}, overrides=overrides or {}))
    session.commit()


def _links(session):
    session.expire_all()
    return {x.link: x.description for x in session.query(WorkLink).filter(WorkLink.work_id == WORK)}


def test_dry_run_reports_and_writes_nothing(db):
    _link(db, DUNE_WIKIDATA)
    _row(db, DUNE_QID)
    report = convert_wikidata_links(db, apply=False, articles_of=Reads())
    assert any(line.startswith('converted') and DUNE_WIKIPEDIA in line for line in report)
    assert DUNE_WIKIDATA in _links(db) and DUNE_WIKIPEDIA not in _links(db)
    assert db.query(Adaptation).filter_by(source='wikipedia').count() == 0


def test_apply_converts_copies_the_row_moves_overrides_and_logs(db):
    _link(db, DUNE_WIKIDATA)
    _row(db, DUNE_QID, overrides={'title_fi': 'Dyyni (1984)'})
    convert_wikidata_links(db, apply=True, user_id=_admin_id(db), articles_of=Reads())
    links = _links(db)
    assert links.get(DUNE_WIKIPEDIA) == 'Wikipedia' and DUNE_WIKIDATA not in links
    article = db.query(Adaptation).filter_by(source='wikipedia', source_id=DUNE_ARTICLE).one()
    assert (article.kind, article.title_fi, article.ext_ids['wikidata']) == ('film', 'Dyyni', DUNE_QID)
    assert article.overrides == {'title_fi': 'Dyyni (1984)'}
    assert db.query(Adaptation).filter_by(source='wikidata', source_id=DUNE_QID).one().overrides == {}
    log = db.query(Log).filter(Log.table_id == WORK, Log.field_name == 'Linkit').order_by(Log.id.desc()).first()
    assert log.user_id == _admin_id(db) and DUNE_WIKIDATA in log.old_value
    lines = work_adaptation_lines(db, db.get(Work, WORK))
    assert [x['links'] for x in lines] == [[{'source': 'wikipedia', 'url': DUNE_WIKIPEDIA}]]
    assert lines[0]['title_fi'] == 'Dyyni (1984)'


def test_the_article_already_on_the_work_removes_the_wikidata_link(db):
    _link(db, DUNE_WIKIDATA)
    _link(db, DUNE_WIKIPEDIA, 'Wikipedia')
    _row(db, DUNE_QID)
    report = convert_wikidata_links(db, apply=True, user_id=_admin_id(db), articles_of=Reads())
    links = _links(db)
    assert DUNE_WIKIDATA not in links and list(links).count(DUNE_WIKIPEDIA) == 1
    assert any(line.startswith('removed') for line in report)


def test_book_items_are_left_alone(db):
    _link(db, NOVEL_WIKIDATA)
    _row(db, NOVEL_QID, error='ei elokuva eikä sarja: Q190192')
    reads = Reads()
    report = convert_wikidata_links(db, apply=True, user_id=_admin_id(db), articles_of=reads)
    assert NOVEL_WIKIDATA in _links(db) and reads.calls == [] and report == []


def test_item_without_article_is_kept_and_listed(db):
    _link(db, DUNE_WIKIDATA)
    _row(db, DUNE_QID)
    report = convert_wikidata_links(db, apply=True, user_id=_admin_id(db), articles_of=Reads(None))
    assert DUNE_WIKIDATA in _links(db)
    assert any(line.startswith('kept') for line in report)


def test_stored_article_is_used_without_a_read(db):
    _link(db, DUNE_WIKIDATA)
    _row(db, DUNE_QID, ext_ids={'_v': '1', 'wikipedia': DUNE_ARTICLE})
    reads = Reads()
    convert_wikidata_links(db, apply=True, user_id=_admin_id(db), articles_of=reads)
    assert reads.calls == [] and DUNE_WIKIPEDIA in _links(db)


def test_second_run_does_nothing(db):
    _link(db, DUNE_WIKIDATA)
    _row(db, DUNE_QID)
    convert_wikidata_links(db, apply=True, user_id=_admin_id(db), articles_of=Reads())
    reads = Reads()
    assert convert_wikidata_links(db, apply=True, user_id=_admin_id(db), articles_of=reads) == []
    assert reads.calls == []


def test_read_failure_is_reported_and_changes_nothing(db):
    _link(db, DUNE_WIKIDATA)
    _row(db, DUNE_QID)
    report = convert_wikidata_links(db, apply=True, user_id=_admin_id(db), articles_of=Reads(AdaptationReadError('down')))
    assert DUNE_WIKIDATA in _links(db)
    assert any(line.startswith('failed') for line in report)


def test_apply_needs_a_user(db):
    with pytest.raises(ValueError):
        convert_wikidata_links(db, apply=True, articles_of=Reads())


def test_one_lookup_for_all_items_and_lines_given_as_they_come(db):
    """ The items without a stored article are looked up together (one batched call), and each report
    line goes to `out` at once, so a long run shows its progress. """
    other_qid = 'Q847094'
    _link(db, DUNE_WIKIDATA)
    _row(db, DUNE_QID)
    db.add(WorkLink(work_id=2950, link=f'https://www.wikidata.org/wiki/{other_qid}', description='Wikidata'))
    db.commit()
    _row(db, other_qid)
    reads, shown = Reads(), []
    try:
        report = convert_wikidata_links(db, apply=False, articles_of=reads, out=shown.append)
        assert len(reads.calls) == 1 and sorted(reads.calls[0]) == sorted([DUNE_QID, other_qid])
        assert shown == report and len(report) == 2
    finally:
        db.query(WorkLink).filter(WorkLink.work_id == 2950, WorkLink.link.like(f'%{other_qid}')).delete(
            synchronize_session=False)
        db.query(Adaptation).filter(Adaptation.source_id == other_qid).delete(synchronize_session=False)
        db.commit()
