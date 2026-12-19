"""
Kirjasampo check: has Kirjasampo added the works tagged
puuttuu_kirjasammosta? (suomisf-ui docs/ui-redesign/implementation/
2026-12-19-kirjasampo-check.md).

The runner is driven with a fake fetcher that serves captured pages
(tests/fixtures/kirjasampo/) and a pacer that never sleeps, so nothing goes
to the network. The API tests patch out the runner thread.

Test data (golden dump): Laulumaa, Jarkko (8075, no Kirjasampo link) wrote
the tagged "Kadotuksen aika" (7270); Rinneoja, Jasu (3771, has a
Kirjasampo link) wrote the tagged "Verenperintö" (7345); "Salaperäisiä
tarinoita" (6286) is tagged and has no author.
"""

import os
from unittest.mock import patch

import pytest
from sqlalchemy import text

from app.impl_kirjasampo_check import (
    RUN_LOCK,
    FetchError,
    create_check,
    run_pending,
    run_worker,
    search_url,
)
from app.impl_works import KIRJASAMPO_MISSING_TAG_ID
from app.orm_decl import (KirjasampoCheck, KirjasampoCheckFinding,
                          KirjasampoCheckItem, Log, PersonLink, User, Work,
                          WorkLink, WorkTag)
from app.route_helpers import new_session

TEST_ADMIN = ('Test Admin', 'testadminpass123')
TEST_USER = ('Test User', 'testpassword123')

LAULUMAA, RINNEOJA = 8075, 3771
KADOTUKSEN_AIKA, VERENPERINTO, NO_AUTHOR_WORK = 7270, 7345, 6286
LAULUMAA_PAGE = (
    "https://www.kirjasampo.fi/fi/kulsa/http%253A%252F%252Fdata.kirjasampo"
    ".fi%252Factor_Laulumaa%25252C%252BJarkko")
KADOTUKSEN_AIKA_KS = (
    "https://www.kirjasampo.fi/fi/kulsa/http%253A%252F%252Fdata.kirjasampo"
    ".fi%252FabstractWork_7605259")
FIXTURES = os.path.join(os.path.dirname(__file__), "..", "fixtures",
                        "kirjasampo")


def _page(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return fh.read()


def _headers(client, who):
    resp = client.post(
        '/api/login', json={'username': who[0], 'password': who[1]})
    assert resp.status_code == 200, resp.get_data(as_text=True)
    return {'Authorization': f'Bearer {resp.get_json()["access_token"]}'}


@pytest.fixture
def admin_h(client):
    return _headers(client, TEST_ADMIN)


@pytest.fixture
def user_h(client):
    return _headers(client, TEST_USER)


def _admin_id():
    session = new_session()
    try:
        return session.query(User).filter(
            User.name == TEST_ADMIN[0]).one().id
    finally:
        session.close()


def _rinneoja_link():
    session = new_session()
    try:
        return session.query(PersonLink).filter(
            PersonLink.person_id == RINNEOJA,
            PersonLink.link.like('%kirjasampo.fi%')).first().link
    finally:
        session.close()


def _clean():
    session = new_session()
    try:
        session.query(KirjasampoCheck).delete()
        session.query(PersonLink).filter(
            PersonLink.person_id == LAULUMAA,
            PersonLink.link.like('%kirjasampo.fi%')).delete(
                synchronize_session=False)
        # The apply tests link Kadotuksen aika and untag it.
        session.query(WorkLink).filter(
            WorkLink.work_id == KADOTUKSEN_AIKA,
            WorkLink.link.like('%kirjasampo.fi%')).delete(
                synchronize_session=False)
        if session.get(WorkTag, (KADOTUKSEN_AIKA,
                                 KIRJASAMPO_MISSING_TAG_ID)) is None:
            session.add(WorkTag(work_id=KADOTUKSEN_AIKA,
                                tag_id=KIRJASAMPO_MISSING_TAG_ID))
        session.commit()
    finally:
        session.close()


@pytest.fixture(autouse=True)
def clean():
    _clean()
    yield
    _clean()


class FakePacer:
    def __init__(self):
        self.waits = 0

    def wait(self):
        self.waits += 1


class FakeFetch:
    """Serves pages by URL; an unknown URL is an empty search page."""

    def __init__(self, pages=None, fail=(), on_call=None):
        self.pages = pages or {}
        self.fail = set(fail)
        self.on_call = on_call
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        if self.on_call:
            self.on_call(len(self.calls))
        if url in self.fail:
            raise FetchError('aikakatkaisu')
        return self.pages.get(url, _page('search_empty.html'))


def _new_check(person_ids=(), work_ids=()):
    session = new_session()
    try:
        check = create_check(session, _admin_id(), list(person_ids),
                             list(work_ids))
        session.commit()
        return check.id
    finally:
        session.close()


def _check(check_id):
    session = new_session()
    try:
        check = session.get(KirjasampoCheck, check_id)
        items = {
            (i.person_id or i.work_id): (i.status, i.note)
            for i in session.query(KirjasampoCheckItem).filter(
                KirjasampoCheckItem.check_id == check_id)}
        findings = [
            (f.work_id, f.url, f.title_only)
            for f in session.query(KirjasampoCheckFinding).filter(
                KirjasampoCheckFinding.check_id == check_id)]
        session.expunge(check)
        return check, items, findings
    finally:
        session.close()


def _laulumaa_pages():
    return {
        search_url('Jarkko Laulumaa'): _page('search_person.html'),
        LAULUMAA_PAGE: _page('person_page_found.html'),
        _rinneoja_link(): _page('person_page.html'),
    }


# --- the runner -----------------------------------------------------------

def test_person_found_by_search_is_linked_and_their_work_found():
    check_id = _new_check([LAULUMAA, RINNEOJA], [NO_AUTHOR_WORK])
    fetch, pacer = FakeFetch(_laulumaa_pages()), FakePacer()
    run_pending(fetch, pacer)

    check, items, findings = _check(check_id)
    assert check.status == 'done' and check.finished_at is not None
    assert (check.total, check.done) == (3, 3)
    assert findings == [(KADOTUKSEN_AIKA, KADOTUKSEN_AIKA_KS, False)]
    assert items[LAULUMAA][0] == 'done'
    assert 'linkki tallennettu' in items[LAULUMAA][1]
    # Rinneoja's saved link is read directly; Verenperintö isn't there.
    assert search_url('Jasu Rinneoja') not in fetch.calls
    assert items[RINNEOJA][0] == 'done'
    # One pacer wait before each call: Laulumaa 2, Rinneoja 1, work 1.
    assert len(fetch.calls) == 4 and pacer.waits == 4

    session = new_session()
    try:
        link = session.query(PersonLink).filter(
            PersonLink.person_id == LAULUMAA,
            PersonLink.link.like('%kirjasampo.fi%')).one()
        assert (link.link, link.description) == (LAULUMAA_PAGE, 'Kirjasampo')
        log = session.query(Log).filter(
            Log.table_name == 'Henkilö', Log.table_id == LAULUMAA,
            Log.field_name == 'Linkit').order_by(Log.id.desc()).first()
        assert log is not None and log.user_id == _admin_id()
    finally:
        session.close()


def test_person_not_in_kirjasampo_saves_nothing():
    check_id = _new_check([LAULUMAA])
    run_pending(FakeFetch(), FakePacer())
    check, items, findings = _check(check_id)
    assert items[LAULUMAA] == ('done', 'ei Kirjasammossa')
    assert findings == []
    session = new_session()
    try:
        assert session.query(PersonLink).filter(
            PersonLink.person_id == LAULUMAA,
            PersonLink.link.like('%kirjasampo.fi%')).count() == 0
    finally:
        session.close()


def test_person_hit_on_another_host_is_not_saved_or_fetched():
    elsewhere = 'https://kirjasampo.fi.example.org/laulumaa'
    page = _page('search_person.html').replace(
        '/fi/kulsa/http%253A%252F%252Fdata.kirjasampo.fi'
        '%252Factor_Laulumaa%25252C%252BJarkko', elsewhere)
    assert elsewhere in page
    check_id = _new_check([LAULUMAA])
    fetch = FakeFetch({search_url('Jarkko Laulumaa'): page})
    run_pending(fetch, FakePacer())
    check, items, findings = _check(check_id)
    assert items[LAULUMAA] == ('done', 'ei Kirjasammossa')
    assert elsewhere not in fetch.calls
    session = new_session()
    try:
        assert session.query(PersonLink).filter(
            PersonLink.person_id == LAULUMAA,
            PersonLink.link.like('%kirjasampo.fi%')).count() == 0
    finally:
        session.close()


def test_work_without_author_is_found_by_title_only():
    session = new_session()
    try:
        title = session.get(Work, NO_AUTHOR_WORK).title
    finally:
        session.close()
    page = (
        '<div class="ctools-collapsible-container" id="result-group-work">'
        '<li class="result-item"><div class="result-title">'
        '<a href="/fi/kulsa/x_1"><h3>' + title + '</h3></a></div></li>'
        '</div>')
    check_id = _new_check(work_ids=[NO_AUTHOR_WORK])
    run_pending(FakeFetch({search_url(title): page}), FakePacer())
    _check_row, items, findings = _check(check_id)
    assert findings == [
        (NO_AUTHOR_WORK, 'https://www.kirjasampo.fi/fi/kulsa/x_1', True)]
    assert items[NO_AUTHOR_WORK][0] == 'done'


def test_failed_call_fails_the_item_and_the_run_goes_on():
    check_id = _new_check([LAULUMAA, RINNEOJA])
    pages = _laulumaa_pages()
    run_pending(FakeFetch(pages, fail=[search_url('Jarkko Laulumaa')]),
                FakePacer())
    check, items, _findings = _check(check_id)
    assert items[LAULUMAA][0] == 'failed'
    assert 'aikakatkaisu' in items[LAULUMAA][1]
    assert items[RINNEOJA][0] == 'done'
    assert check.status == 'done' and check.done == 2


def test_stop_ends_the_run_before_the_next_call():
    check_id = _new_check([LAULUMAA, RINNEOJA], [NO_AUTHOR_WORK])

    def stop_after_first_call(n):
        if n == 1:
            session = new_session()
            try:
                session.get(KirjasampoCheck, check_id).status = 'stopped'
                session.commit()
            finally:
                session.close()

    fetch = FakeFetch(_laulumaa_pages(), on_call=stop_after_first_call)
    run_pending(fetch, FakePacer())
    check, items, _findings = _check(check_id)
    assert check.status == 'stopped'
    assert len(fetch.calls) == 1
    assert items[RINNEOJA][0] == 'pending'
    assert items[NO_AUTHOR_WORK][0] == 'pending'


def test_a_restarted_run_does_only_the_pending_items():
    check_id = _new_check([LAULUMAA, RINNEOJA])
    session = new_session()
    try:
        item = session.query(KirjasampoCheckItem).filter(
            KirjasampoCheckItem.check_id == check_id,
            KirjasampoCheckItem.person_id == LAULUMAA).one()
        item.status, item.note = 'done', 'ei Kirjasammossa'
        session.get(KirjasampoCheck, check_id).done = 1
        session.commit()
    finally:
        session.close()
    fetch = FakeFetch(_laulumaa_pages())
    run_pending(fetch, FakePacer())
    check, _items, _findings = _check(check_id)
    assert fetch.calls == [_rinneoja_link()]
    assert check.status == 'done' and check.done == 2


def test_runner_needs_the_lock():
    _new_check([LAULUMAA])
    session = new_session()
    try:
        holder = session.connection()
        assert holder.execute(text('SELECT pg_try_advisory_lock(:k)'),
                              {'k': RUN_LOCK}).scalar()
        fetch = FakeFetch()
        assert run_worker(fetch, FakePacer()) is False
        assert fetch.calls == []
        holder.execute(text('SELECT pg_advisory_unlock(:k)'),
                       {'k': RUN_LOCK})
        assert run_worker(fetch, FakePacer()) is True
        assert len(fetch.calls) == 1
    finally:
        session.close()


# --- the API --------------------------------------------------------------

def test_status_and_start_are_admin_only(client, user_h):
    assert client.get('/api/kirjasampo/check').status_code == 401
    assert client.get('/api/kirjasampo/check',
                      headers=user_h).status_code == 403
    assert client.post('/api/kirjasampo/check',
                       headers=user_h).status_code == 403
    assert client.post('/api/kirjasampo/check/stop',
                       headers=user_h).status_code == 403


def _counted_from_db():
    session = new_session()
    try:
        tagged = [r[0] for r in session.execute(text(
            'SELECT work_id FROM suomisf.worktag WHERE tag_id = :t'),
            {'t': KIRJASAMPO_MISSING_TAG_ID})]
        authors = session.execute(text(
            'SELECT count(DISTINCT person_id) FROM suomisf.workcontributor '
            'WHERE role_id = 1 AND work_id = ANY(:w)'),
            {'w': tagged}).scalar()
        authored = session.execute(text(
            'SELECT count(DISTINCT work_id) FROM suomisf.workcontributor '
            'WHERE role_id = 1 AND work_id = ANY(:w)'),
            {'w': tagged}).scalar()
        return {'works': len(tagged), 'authors': authors,
                'without_author': len(tagged) - authored}
    finally:
        session.close()


def test_status_without_any_check(client, admin_h):
    resp = client.get('/api/kirjasampo/check', headers=admin_h)
    assert resp.status_code == 200
    body = resp.get_json()
    to_check = body.pop('to_check')
    assert body == {'running': False, 'latest': None, 'last_finished': None}
    assert to_check == _counted_from_db()
    assert to_check['works'] > 0 and to_check['authors'] > 0
    assert to_check['without_author'] >= 1  # Salaperäisiä tarinoita


@patch('app.impl_kirjasampo_check.spawn_runner')
def test_to_check_matches_the_items_of_a_started_check(spawn, client,
                                                      admin_h):
    to_check = client.get('/api/kirjasampo/check',
                          headers=admin_h).get_json()['to_check']
    client.post('/api/kirjasampo/check', headers=admin_h)
    latest = client.get('/api/kirjasampo/check',
                        headers=admin_h).get_json()['latest']
    assert latest['total'] == (to_check['authors']
                               + to_check['without_author'])


@patch('app.impl_kirjasampo_check.spawn_runner')
def test_start_builds_items_and_refuses_a_second_start(spawn, client,
                                                       admin_h):
    resp = client.post('/api/kirjasampo/check', headers=admin_h)
    assert resp.status_code == 201, resp.get_data(as_text=True)
    spawn.assert_called_once()
    status = client.get('/api/kirjasampo/check', headers=admin_h).get_json()
    assert status['running'] is True
    latest = status['latest']
    assert latest['status'] == 'running'
    assert latest['started_by'] == {'id': _admin_id(),
                                    'name': TEST_ADMIN[0]}
    session = new_session()
    try:
        items = session.query(KirjasampoCheckItem).filter(
            KirjasampoCheckItem.check_id == latest['id']).all()
    finally:
        session.close()
    persons = {i.person_id for i in items if i.person_id}
    works = {i.work_id for i in items if i.work_id}
    assert {LAULUMAA, RINNEOJA} <= persons
    assert NO_AUTHOR_WORK in works
    assert KADOTUKSEN_AIKA not in works  # it has an author
    assert latest['total'] == len(items) == len(persons) + len(works)

    again = client.post('/api/kirjasampo/check', headers=admin_h)
    assert again.status_code == 409
    spawn.assert_called_once()


@patch('app.impl_kirjasampo_check.spawn_runner')
def test_stop(spawn, client, admin_h):
    assert client.post('/api/kirjasampo/check/stop',
                       headers=admin_h).status_code == 409
    client.post('/api/kirjasampo/check', headers=admin_h)
    resp = client.post('/api/kirjasampo/check/stop', headers=admin_h)
    assert resp.status_code == 200
    status = client.get('/api/kirjasampo/check', headers=admin_h).get_json()
    assert status['running'] is False
    assert status['latest']['status'] == 'stopped'
    assert status['last_finished']['id'] == status['latest']['id']


def test_status_lists_findings_and_linked_people(client, admin_h):
    check_id = _new_check([LAULUMAA, RINNEOJA])
    run_pending(FakeFetch(_laulumaa_pages()), FakePacer())
    status = client.get('/api/kirjasampo/check', headers=admin_h).get_json()
    latest = status['latest']
    assert latest['id'] == check_id and latest['status'] == 'done'
    assert latest['current'] is None
    finding_ids = [f.pop('id') for f in latest['findings']]
    assert all(isinstance(i, int) for i in finding_ids)
    assert latest['findings'] == [{
        'work': {'id': KADOTUKSEN_AIKA, 'title': 'Kadotuksen aika',
                 'author_str': 'Laulumaa, Jarkko'},
        'url': KADOTUKSEN_AIKA_KS,
        'kirjasampo_title': 'Kadotuksen aika',
        'title_only': False,
        'linked': False,
        'tagged': True,
    }]
    assert latest['people_linked'] == [
        {'id': LAULUMAA, 'name': 'Laulumaa, Jarkko'}]
    assert status['last_finished']['id'] == check_id
    assert status['last_finished']['findings'] == 1


# --- applying a finding ---------------------------------------------------

def _finding_id():
    check_id = _new_check([LAULUMAA])
    run_pending(FakeFetch(_laulumaa_pages()), FakePacer())
    session = new_session()
    try:
        return session.query(KirjasampoCheckFinding).filter(
            KirjasampoCheckFinding.check_id == check_id).one().id
    finally:
        session.close()


def _work_state():
    session = new_session()
    try:
        links = [wl.link for wl in session.query(WorkLink).filter(
            WorkLink.work_id == KADOTUKSEN_AIKA,
            WorkLink.link.like('%kirjasampo.fi%'))]
        tagged = session.get(
            WorkTag, (KADOTUKSEN_AIKA, KIRJASAMPO_MISSING_TAG_ID)) is not None
        return links, tagged
    finally:
        session.close()


def _apply(client, headers, finding_id):
    return client.post(f'/api/kirjasampo/check/findings/{finding_id}/apply',
                       headers=headers)


def test_apply_links_the_work_and_removes_the_tag(client, admin_h):
    finding_id = _finding_id()
    assert _work_state() == ([], True)
    resp = _apply(client, admin_h, finding_id)
    assert resp.status_code == 200, resp.get_data(as_text=True)
    assert resp.get_json() == {'linked': True, 'untagged': True}
    assert _work_state() == ([KADOTUKSEN_AIKA_KS], False)

    session = new_session()
    try:
        fields = {(lg.field_name, lg.user_id) for lg in session.query(
            Log).filter(Log.table_name == 'Teos',
                        Log.table_id == KADOTUKSEN_AIKA)}
        assert {('Linkit', _admin_id()),
                ('Asiasanat', _admin_id())} <= fields
    finally:
        session.close()

    finding = client.get('/api/kirjasampo/check',
                         headers=admin_h).get_json()['latest']['findings'][0]
    assert (finding['linked'], finding['tagged']) == (True, False)


def test_apply_twice_changes_nothing_more(client, admin_h):
    finding_id = _finding_id()
    _apply(client, admin_h, finding_id)
    resp = _apply(client, admin_h, finding_id)
    assert resp.status_code == 200
    assert resp.get_json() == {'linked': False, 'untagged': False}
    assert _work_state() == ([KADOTUKSEN_AIKA_KS], False)


def test_apply_keeps_an_existing_kirjasampo_link(client, admin_h):
    finding_id = _finding_id()
    other = 'https://www.kirjasampo.fi/fi/kulsa/toinen'
    session = new_session()
    try:
        session.add(WorkLink(work_id=KADOTUKSEN_AIKA, link=other,
                             description='Kirjasampo'))
        session.commit()
    finally:
        session.close()
    resp = _apply(client, admin_h, finding_id)
    assert resp.get_json() == {'linked': False, 'untagged': True}
    assert _work_state() == ([other], False)


def test_apply_is_admin_only_and_needs_a_finding(client, admin_h, user_h):
    finding_id = _finding_id()
    assert _apply(client, {}, finding_id).status_code == 401
    assert _apply(client, user_h, finding_id).status_code == 403
    assert _apply(client, admin_h, 999999999).status_code == 404
    assert _work_state() == ([], True)
