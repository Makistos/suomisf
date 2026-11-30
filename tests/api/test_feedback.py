"""
Palaute: messages to the admins (suomisf-ui docs/ui-redesign/pages/feedback.md,
implementation plan docs/ui-redesign/implementation/2026-11-30-feedback.md).

Every row these tests create is deleted afterwards (see `_clean`). Visitor
addresses come from 203.0.113.0/24 (reserved for documentation).
"""

import pytest

from app.orm_decl import Feedback, FeedbackEntry, FeedbackImage, User
from app.route_helpers import new_session

TEST_ADMIN = ('Test Admin', 'testadminpass123')
TEST_USER = ('Test User', 'testpassword123')


def _headers(client, who):
    resp = client.post(
        '/api/login', json={'username': who[0], 'password': who[1]}
    )
    assert resp.status_code == 200, resp.get_data(as_text=True)
    return {'Authorization': f'Bearer {resp.get_json()["access_token"]}'}


@pytest.fixture
def user_h(client):
    return _headers(client, TEST_USER)


@pytest.fixture
def admin_h(client):
    return _headers(client, TEST_ADMIN)


def _clean():
    session = new_session()
    try:
        session.query(Feedback).delete()
        session.query(User).filter(User.name.like('feedback-test-%')).delete(
            synchronize_session=False
        )
        session.commit()
    finally:
        session.close()


@pytest.fixture(autouse=True)
def clean():
    _clean()
    yield
    _clean()


def test_tables_exist():
    session = new_session()
    try:
        fb = Feedback(kind='data', status='unread')
        entry = FeedbackEntry(text='Kansi on väärä.', from_admin=False)
        entry.images.append(
            FeedbackImage(image_src='/static/images/feedback/x.jpg')
        )
        fb.entries.append(entry)
        session.add(fb)
        session.commit()
        fid = fb.id
    finally:
        session.close()
    session = new_session()
    try:
        fb = session.query(Feedback).get(fid)
        assert fb.kind == 'data' and fb.status == 'unread'
        assert [e.text for e in fb.entries] == ['Kansi on väärä.']
        assert fb.entries[0].images[0].image_src.endswith('x.jpg')
    finally:
        session.close()


def test_deleting_a_user_keeps_their_messages():
    session = new_session()
    try:
        user = User(name='feedback-test-user')
        session.add(user)
        session.commit()
        fb = Feedback(kind='other', status='unread', user_id=user.id)
        fb.entries.append(
            FeedbackEntry(
                text='Hei!', from_admin=False, author_user_id=user.id
            )
        )
        session.add(fb)
        session.commit()
        fid = fb.id
        session.delete(user)
        session.commit()
    finally:
        session.close()
    session = new_session()
    try:
        fb = session.query(Feedback).get(fid)
        assert fb is not None
        assert fb.user_id is None
        assert fb.entries[0].author_user_id is None
    finally:
        session.close()


# --- Task 2: sending a message ---------------------------------------------

IP = '203.0.113.21'
OTHER_IP = '203.0.113.22'


def _send(client, body=None, ip=IP, headers=None, **fields):
    data = {'kind': 'data', 'text': 'WSOY:n 1976 painoksen kansi on väärä.'}
    data.update(body or {})
    data.update(fields)
    h = {'X-Real-IP': ip}
    h.update(headers or {})
    return client.post('/api/feedback', json=data, headers=h)


def _feedback(fid):
    session = new_session()
    try:
        fb = session.query(Feedback).get(fid)
        if fb is not None:
            _ = [(e.text, e.from_admin, e.author_user_id) for e in fb.entries]
        return fb
    finally:
        session.close()


def test_a_visitor_sends_a_message(client):
    resp = _send(
        client,
        page_kind='work',
        page_id=3984,
        page_title='Pimeyden vasen käsi',
        page_url='/works/3984',
        email='lukija@example.fi',
    )
    assert resp.status_code == 201, resp.get_data(as_text=True)
    body = resp.get_json()
    assert isinstance(body['id'], int) and body['upload_token']
    fb = _feedback(body['id'])
    assert fb.status == 'unread' and fb.kind == 'data' and fb.user_id is None
    assert fb.email == 'lukija@example.fi'
    assert (fb.page_kind, fb.page_id, fb.page_url) == (
        'work',
        3984,
        '/works/3984',
    )
    assert fb.ip_hash and IP not in fb.ip_hash and len(fb.ip_hash) == 64
    assert [(e.text, e.from_admin) for e in fb.entries] == [
        ('WSOY:n 1976 painoksen kansi on väärä.', False)
    ]
    # the token is stored only as its hash (S7)
    assert fb.upload_token and fb.upload_token != body['upload_token']


def test_a_signed_in_user_sends_without_a_token(client, user_h):
    resp = _send(client, headers=user_h)
    assert resp.status_code == 201
    body = resp.get_json()
    assert body['upload_token'] is None
    fb = _feedback(body['id'])
    assert (
        fb.user_id is not None and fb.entries[0].author_user_id == fb.user_id
    )


def test_text_length_limits(client):
    assert (
        _send(client, text='x' * 9).get_json()['msg']
        == 'Viesti on liian lyhyt.'
    )
    assert _send(client, text='ä😀' + 'x' * 4998).status_code == 201
    resp = _send(client, text='x' * 5001, ip=OTHER_IP)
    assert (
        resp.status_code == 400
        and resp.get_json()['msg'] == 'Viesti on liian pitkä.'
    )


@pytest.mark.parametrize(
    'email', ['ei-osoite', 'a@b', 'a@b.fi\nBcc: c@d.fi', 'x' * 250 + '@b.fi']
)
def test_a_bad_email_is_refused(client, email):
    resp = _send(client, email=email)
    assert (
        resp.status_code == 400
        and resp.get_json()['msg'] == 'Sähköpostiosoite ei kelpaa.'
    )


def test_an_unknown_kind_is_refused(client):
    assert _send(client, kind='spam').status_code == 400


@pytest.mark.parametrize(
    'url',
    [
        'https://evil.example/x',
        '//evil.example/x',
        '/works/1\\evil',
        'works/1',
    ],
)
def test_a_page_url_outside_the_site_is_dropped(client, url):
    resp = _send(client, page_url=url)
    assert resp.status_code == 201
    assert _feedback(resp.get_json()['id']).page_url is None


def test_the_bot_trap_saves_nothing(client):
    session = new_session()
    before = session.query(Feedback).count()
    session.close()
    resp = _send(client, website='http://spam.example')
    assert resp.status_code == 201
    session = new_session()
    assert session.query(Feedback).count() == before
    session.close()


def test_the_send_limit(client):
    for _ in range(5):
        assert _send(client).status_code == 201
    resp = _send(client)
    assert resp.status_code == 429
    assert resp.get_json()['msg'] == (
        'Olet lähettänyt monta viestiä lyhyessä ajassa. '
        'Yritä myöhemmin uudelleen.'
    )
    # a forged X-Forwarded-For doesn't help: the limit follows
    # nginx's X-Real-IP (S2)
    assert (
        _send(client, headers={'X-Forwarded-For': '198.51.100.9'}).status_code
        == 429
    )
    assert _send(client, ip=OTHER_IP).status_code == 201


def test_creating_logs_neither_email_nor_text(client, caplog):
    caplog.set_level('DEBUG')
    _send(client, text='Salainen viesti tekstinä', email='piilo@example.fi')
    assert 'piilo@example.fi' not in caplog.text
    assert 'Salainen viesti tekstinä' not in caplog.text
