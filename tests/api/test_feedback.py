"""
Palaute: messages to the admins (suomisf-ui docs/ui-redesign/pages/feedback.md,
implementation plan docs/ui-redesign/implementation/2026-11-30-feedback.md).

Every row these tests create is deleted afterwards (see `_clean`). Visitor
addresses come from 203.0.113.0/24 (reserved for documentation).
"""

import pytest

from app.impl_feedback import ip_hash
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
# Where the test client's own connection comes from.
SOCKET_IP = '127.0.0.1'


def _send(client, body=None, ip=IP, headers=None, **fields):
    """ip=None sends no X-Real-IP: the backend reached past nginx."""
    data = {'kind': 'data', 'text': 'WSOY:n 1976 painoksen kansi on väärä.'}
    data.update(body or {})
    data.update(fields)
    h = {} if ip is None else {'X-Real-IP': ip}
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


def test_limit_uses_x_real_ip_before_socket_address(client):
    # Behind nginx every request comes from nginx's own address, so
    # the header is what tells senders apart. The socket's address
    # counts only for a request that names no address in the header.
    for _ in range(5):
        direct = _send(client, ip=None)
        assert direct.status_code == 201
    assert _send(client, ip=None).status_code == 429
    assert _send(client, ip='').status_code == 429

    behind_nginx = _send(client)

    assert behind_nginx.status_code == 201
    assert ip_hash(IP) != ip_hash(SOCKET_IP)
    stored = _feedback(behind_nginx.get_json()['id']).ip_hash
    assert stored == ip_hash(IP)
    assert _feedback(direct.get_json()['id']).ip_hash == ip_hash(SOCKET_IP)


def test_creating_logs_neither_email_nor_text(client, caplog):
    caplog.set_level('DEBUG')
    _send(client, text='Salainen viesti tekstinä', email='piilo@example.fi')
    assert 'piilo@example.fi' not in caplog.text
    assert 'Salainen viesti tekstinä' not in caplog.text


# --- Task 3: pictures -------------------------------------------------------

import datetime  # noqa: E402
import io  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from app import app as flask_app  # noqa: E402


def _png(width=300, height=200):
    image = np.full((height, width, 3), 180, dtype=np.uint8)
    return cv2.imencode('.png', image)[1].tobytes()


def _jpeg_with_exif(marker=b'GPS-TEST-MARKER-60.1699N'):
    jpeg = cv2.imencode('.jpg', np.full((120, 160, 3), 90, np.uint8))[1]
    jpeg = jpeg.tobytes()
    payload = b'Exif\x00\x00' + marker
    app1 = b'\xff\xe1' + (len(payload) + 2).to_bytes(2, 'big') + payload
    return jpeg[:2] + app1 + jpeg[2:]


def _upload(client, fid, data, name='kuva.png', token=None, headers=None,
            entry_id=None):
    h = dict(headers or {})
    if token:
        h['X-Upload-Token'] = token
    form = {'file': (io.BytesIO(data), name)}
    if entry_id is not None:
        form['entry_id'] = str(entry_id)
    return client.post(f'/api/feedback/{fid}/images', data=form,
                       headers=h, content_type='multipart/form-data')


def _stored_path(image_src):
    name = image_src.rsplit('/', 1)[1]
    return os.path.join(flask_app.config['FEEDBACK_IMG_SAVELOC'], name)


def _visitor_message(client, ip=IP):
    body = _send(client, ip=ip).get_json()
    return body['id'], body['upload_token']


def test_a_picture_is_stored_with_a_random_name_and_a_thumbnail(client):
    fid, token = _visitor_message(client)
    resp = _upload(client, fid, _png(), token=token)
    assert resp.status_code == 201, resp.get_data(as_text=True)
    src = resp.get_json()['image_src']
    assert re.fullmatch(r'/static/images/feedback/[0-9a-f]{32}\.png', src)
    path = _stored_path(src)
    assert os.path.exists(path)
    thumbs = os.path.join(os.path.dirname(path), 'thumbs')
    assert os.path.exists(os.path.join(
        thumbs, os.path.basename(path).rsplit('.', 1)[0] + '.webp'))


def test_a_non_image_is_refused(client):
    fid, token = _visitor_message(client)
    resp = _upload(client, fid, b'<script>alert(1)</script>', 'x.jpg', token)
    assert resp.status_code == 400
    assert resp.get_json()['msg'] == 'Kuva ei kelpaa.'


def _blank_png(width, height):
    # built by hand: OpenCV refuses to encode past its own pixel cap
    import struct
    import zlib

    def chunk(kind, data):
        body = kind + data
        crc = zlib.crc32(body) & 0xFFFFFFFF
        return struct.pack('>I', len(data)) + body + struct.pack('>I', crc)

    comp = zlib.compressobj(9)
    row = b'\x00' * (width + 1)
    idat = b''.join(comp.compress(row) for _ in range(height))
    idat += comp.flush()
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 0, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr)
            + chunk(b'IDAT', idat) + chunk(b'IEND', b''))


def test_a_decompression_bomb_is_refused(client):
    # 7000 x 7000 = 49 MP > the 40 MP cap (S3); about 50 kB as PNG
    bomb = _blank_png(7000, 7000)
    assert len(bomb) < 1024 * 1024
    fid, token = _visitor_message(client)
    resp = _upload(client, fid, bomb, 'iso.png', token)
    assert resp.status_code == 400
    assert resp.get_json()['msg'] == 'Kuva ei kelpaa.'


def test_a_big_picture_is_scaled_down(client):
    fid, token = _visitor_message(client)
    resp = _upload(client, fid, _png(3000, 1500), token=token)
    stored = cv2.imread(_stored_path(resp.get_json()['image_src']))
    assert stored.shape[1] == 2000 and stored.shape[0] == 1000


def test_metadata_is_dropped(client):
    fid, token = _visitor_message(client)
    resp = _upload(client, fid, _jpeg_with_exif(), 'kuva.jpg', token)
    assert resp.status_code == 201
    with open(_stored_path(resp.get_json()['image_src']), 'rb') as f:
        assert b'GPS-TEST-MARKER' not in f.read()


def test_a_too_large_request_is_refused(client):
    fid, token = _visitor_message(client)
    resp = _upload(client, fid, b'\x00' * (7 * 1024 * 1024), 'iso.jpg', token)
    assert resp.status_code == 413


def test_upload_token_is_bound_to_its_message_time_and_count(client):
    fid, token = _visitor_message(client)
    other, _ = _visitor_message(client, ip=OTHER_IP)
    assert _upload(client, other, _png(), token=token).status_code == 403
    assert _upload(client, fid, _png(), token='arvaus').status_code == 403
    for _ in range(3):
        assert _upload(client, fid, _png(), token=token).status_code == 201
    resp = _upload(client, fid, _png(), token=token)
    assert resp.status_code == 400
    assert resp.get_json()['msg'] == 'Enintään 3 kuvaa.'


def test_an_expired_token_is_refused(client):
    fid, token = _visitor_message(client)
    session = new_session()
    try:
        fb = session.query(Feedback).get(fid)
        fb.upload_token_expires = (datetime.datetime.now()
                                   - datetime.timedelta(minutes=1))
        session.commit()
    finally:
        session.close()
    assert _upload(client, fid, _png(), token=token).status_code == 403


def test_a_signed_in_sender_and_an_admin_upload_with_login(
        client, user_h, admin_h):
    fid = _send(client, headers=user_h).get_json()['id']
    assert _upload(client, fid, _png(), headers=user_h).status_code == 201
    first = _feedback(fid).entries[0].id
    resp = _upload(client, fid, _png(), headers=admin_h, entry_id=first)
    assert resp.status_code == 201
    vid, _ = _visitor_message(client, ip=OTHER_IP)
    assert _upload(client, vid, _png(), headers=user_h).status_code == 403


# --- Task 4: the sender's side ---------------------------------------------


def _entry(client, fid, text, headers):
    return client.post(f'/api/feedback/{fid}/entries', json={'text': text},
                       headers=headers)


def test_api_me_returns_the_callers_email(client, user_h):
    body = client.get('/api/me', headers=user_h).get_json()
    session = new_session()
    try:
        expected = session.query(User.email).filter(
            User.name == TEST_USER[0]).scalar()
    finally:
        session.close()
    assert 'email' in body and body['email'] == expected


def test_the_sender_sees_their_messages_but_no_admin_notes_or_email(
        client, user_h):
    fid = _send(client, headers=user_h, email='oma@example.fi')\
        .get_json()['id']
    session = new_session()
    try:
        fb = session.query(Feedback).get(fid)
        fb.admin_notes = '<p>sisäinen</p>'
        session.commit()
    finally:
        session.close()
    rows = client.get('/api/feedback/mine', headers=user_h).get_json()
    row = next(r for r in rows if r['id'] == fid)
    assert row['status'] == 'unread' and row['unseen_replies'] == 0
    assert row['first_line'].startswith('WSOY:n 1976')
    one = client.get(f'/api/feedback/mine/{fid}', headers=user_h).get_json()
    assert [e['text'] for e in one['entries']] == [
        'WSOY:n 1976 painoksen kansi on väärä.']
    assert one['entries'][0]['author'] is None
    for key in ('admin_notes', 'email', 'ip_hash', 'upload_token'):
        assert key not in one and key not in row


def test_another_user_cannot_open_or_answer(client, user_h, admin_h):
    fid = _send(client, ip=OTHER_IP).get_json()['id']   # a visitor's
    assert client.get(f'/api/feedback/mine/{fid}',
                      headers=user_h).status_code == 404
    assert _entry(client, fid, 'Minäkin huomasin.', user_h).status_code == 404
    assert client.get('/api/feedback/mine').status_code == 401


def test_replies_move_the_status_and_the_unseen_count(client, user_h, admin_h):
    fid = _send(client, headers=user_h).get_json()['id']
    resp = _entry(client, fid, 'Kiitos, korjattu on.', admin_h)
    assert resp.status_code == 201
    assert _feedback(fid).status == 'replied'
    counts = client.get('/api/feedback/counts', headers=user_h).get_json()
    assert counts['unseen_replies'] == 1 and 'unread' not in counts
    one = client.get(f'/api/feedback/mine/{fid}', headers=user_h).get_json()
    assert one['entries'][-1]['from_admin'] is True
    assert one['entries'][-1]['author'] == TEST_ADMIN[0]
    counts = client.get('/api/feedback/counts', headers=user_h).get_json()
    assert counts['unseen_replies'] == 0
    assert _entry(client, fid, 'Hienoa, kiitos!', user_h).status_code == 201
    assert _feedback(fid).status == 'unread'


def test_an_admin_cannot_reply_to_a_visitor_in_the_site(client, admin_h):
    fid = _send(client, email='vieras@example.fi').get_json()['id']
    resp = _entry(client, fid, 'Vastaus sivustolla.', admin_h)
    assert resp.status_code == 400
    assert resp.get_json()['msg'] == 'Vierailijalle vastataan sähköpostilla.'


def test_counts_for_an_admin(client, admin_h):
    _send(client)
    counts = client.get('/api/feedback/counts', headers=admin_h).get_json()
    assert counts['unread'] >= 1
    assert set(counts['by_status']) == {'unread', 'read', 'replied', 'done'}


# --- Task 5: the admin's side ----------------------------------------------

ADMIN_ROUTES = [
    ('get', '/api/feedback'),
    ('get', '/api/feedback/{id}'),
    ('put', '/api/feedback/{id}'),
    ('post', '/api/feedback/{id}/remove-personal-data'),
    ('delete', '/api/feedback/{id}'),
]


@pytest.mark.parametrize('method,path', ADMIN_ROUTES)
def test_admin_routes_refuse_others(client, user_h, method, path):
    fid = _send(client).get_json()['id']
    url = path.format(id=fid)
    call = getattr(client, method)
    assert call(url).status_code in (401, 403)
    assert call(url, headers=user_h, json={}).status_code in (401, 403)


def test_the_list_filters_and_counts(client, admin_h):
    a = _send(client, kind='data').get_json()['id']
    b = _send(client, kind='bug', ip=OTHER_IP).get_json()['id']
    client.put(f'/api/feedback/{b}', json={'status': 'done'},
                 headers=admin_h)
    body = client.get('/api/feedback', headers=admin_h).get_json()
    ids = [r['id'] for r in body['rows']]
    assert a in ids and b not in ids          # default: open ones
    assert body['counts']['done'] >= 1 and body['counts']['open'] >= 1
    row = next(r for r in body['rows'] if r['id'] == a)
    assert row['sender'] == {'user': None, 'has_email': False}
    done = client.get('/api/feedback?status=done&kind=bug',
                      headers=admin_h).get_json()
    assert [r['id'] for r in done['rows']] == [b]


def test_opening_marks_read_once(client, admin_h):
    fid = _send(client, email='vieras@example.fi').get_json()['id']
    body = client.get(f'/api/feedback/{fid}', headers=admin_h).get_json()
    assert body['status'] == 'read' and body['email'] == 'vieras@example.fi'
    assert _feedback(fid).status == 'read'
    client.put(f'/api/feedback/{fid}', json={'status': 'done'},
                 headers=admin_h)
    client.get(f'/api/feedback/{fid}', headers=admin_h)
    assert _feedback(fid).status == 'done'


def test_replied_needs_a_way_to_answer(client, admin_h):
    fid = _send(client).get_json()['id']
    resp = client.put(f'/api/feedback/{fid}', json={'status': 'replied'},
                        headers=admin_h)
    assert resp.status_code == 400
    assert resp.get_json()['msg'] == 'Ei sähköpostia, johon vastata.'
    fid = _send(client, email='a@example.fi', ip=OTHER_IP).get_json()['id']
    assert client.put(f'/api/feedback/{fid}', json={'status': 'replied'},
                        headers=admin_h).status_code == 200


def test_admin_notes_are_sanitised(client, admin_h):
    fid = _send(client).get_json()['id']
    dirty = ('<script>x</script><p onclick="y"><b>ok</b></p>'
             '<a href="javascript:z">l</a><a href="https://a.fi">m</a>')
    resp = client.put(f'/api/feedback/{fid}', json={'admin_notes': dirty},
                        headers=admin_h)
    assert resp.status_code == 200
    notes = _feedback(fid).admin_notes
    assert '<script' not in notes and 'onclick' not in notes
    assert 'javascript:' not in notes
    assert '<b>ok</b>' in notes and 'href="https://a.fi"' in notes
    body = client.get(f'/api/feedback/{fid}', headers=admin_h).get_json()
    assert body['admin_notes_by'] == TEST_ADMIN[0] and body['admin_notes_at']


def test_removing_personal_data_keeps_the_rest(client, user_h, admin_h):
    fid = _send(client, headers=user_h, email='poisto@example.fi')\
        .get_json()['id']
    src = _upload(client, fid, _png(), headers=user_h).get_json()['image_src']
    assert os.path.exists(_stored_path(src))
    resp = client.post(f'/api/feedback/{fid}/remove-personal-data',
                       headers=admin_h)
    assert resp.status_code == 200
    fb = _feedback(fid)
    assert fb.email is None and fb.ip_hash is None
    assert fb.user_id is not None  # the account link stays
    assert fb.personal_data_removed_at is not None
    assert not os.path.exists(_stored_path(src))
    body = client.get(f'/api/feedback/{fid}', headers=admin_h).get_json()
    assert body['entries'][0]['images'] == []
    assert body['entries'][0]['text'].startswith('WSOY:n')


def test_deleting_removes_everything(client, admin_h):
    fid, token = _visitor_message(client)
    src = _upload(client, fid, _png(), token=token).get_json()['image_src']
    assert client.delete(f'/api/feedback/{fid}',
                         headers=admin_h).status_code == 200
    assert _feedback(fid) is None
    assert not os.path.exists(_stored_path(src))


# --- Task 6: Discord --------------------------------------------------------

import app.discord as discord  # noqa: E402


class _Posts:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, url, json=None, timeout=None):
        self.calls.append({'url': url, 'json': json, 'timeout': timeout})
        if self.fail:
            raise discord.requests.ConnectionError('down')

        class _Resp:
            ok = True
            status_code = 204
        return _Resp()


@pytest.fixture
def hook(monkeypatch):
    posts = _Posts()
    monkeypatch.setitem(flask_app.config, 'DISCORD_FEEDBACK_WEBHOOK',
                        'https://discord.test/api/webhooks/1/abc')
    monkeypatch.setattr(discord.requests, 'post', posts)
    return posts


def test_a_new_message_is_posted_without_personal_data(client, hook):
    fid = _send(client, email='salainen@example.fi',
                text='Kansi on väärä [x](http://y) @everyone',
                page_title='Pimeyden vasen käsi',
                page_url='/works/3984').get_json()['id']
    assert len(hook.calls) == 1
    call = hook.calls[0]
    body = call['json']
    content = body['content']
    assert body['allowed_mentions'] == {'parse': []}
    assert call['timeout'] == 5
    assert 'Virhe tai puute tiedoissa' in content
    assert 'Pimeyden vasen käsi' in content and '/works/3984' in content
    assert 'vieras' in content
    assert f'/admin?tyokalu=palaute&viesti={fid}' in content
    assert '\\[x\\]\\(http://y\\)' in content
    assert 'salainen@example.fi' not in content and IP not in content


def test_the_excerpt_is_200_characters(client, hook):
    _send(client, text='a' * 300)
    assert 'a' * 200 in hook.calls[0]['json']['content']
    assert 'a' * 201 not in hook.calls[0]['json']['content']


def test_no_webhook_no_post(client, monkeypatch):
    posts = _Posts()
    monkeypatch.setitem(flask_app.config, 'DISCORD_FEEDBACK_WEBHOOK', '')
    monkeypatch.setattr(discord.requests, 'post', posts)
    assert _send(client).status_code == 201
    assert posts.calls == []


def test_discord_down_still_saves(client, monkeypatch, caplog):
    posts = _Posts(fail=True)
    monkeypatch.setitem(flask_app.config, 'DISCORD_FEEDBACK_WEBHOOK',
                        'https://discord.test/api/webhooks/1/abc')
    monkeypatch.setattr(discord.requests, 'post', posts)
    resp = _send(client)
    assert resp.status_code == 201
    assert _feedback(resp.get_json()['id']) is not None
    assert 'discord.test/api/webhooks' not in caplog.text


def test_a_followup_is_posted_but_an_admin_reply_is_not(
        client, hook, user_h, admin_h):
    fid = _send(client, headers=user_h).get_json()['id']
    hook.calls.clear()
    _entry(client, fid, 'Kiitos, korjattu on.', admin_h)
    assert hook.calls == []
    _entry(client, fid, 'Vielä yksi asia tästä.', user_h)
    assert len(hook.calls) == 1
    assert f'Uusi vastaus viestiin #{fid}' in hook.calls[0]['json']['content']


def test_the_bot_trap_posts_nothing(client, hook):
    _send(client, website='x')
    assert hook.calls == []


# --- Final review fixes -----------------------------------------------------


def test_an_admin_adds_pictures_to_their_own_message(client, admin_h):
    # I-1: an admin who sends a message (as its sender) uploads without
    # entry_id, as the dialog does
    fid = _send(client, headers=admin_h).get_json()['id']
    assert _upload(client, fid, _png(), headers=admin_h).status_code == 201


@pytest.mark.parametrize('url', ['/\t/evil.example/x', '/\n/evil.example/x',
                                 '/\r/evil.example/x', '/works/1 x'])
def test_control_characters_in_a_page_url_drop_it(client, url):
    # I-2: browsers drop tab/CR/LF, so '/\t/evil' would become '//evil'
    resp = _send(client, page_url=url)
    assert resp.status_code == 201
    assert _feedback(resp.get_json()['id']).page_url is None


def test_discord_gets_the_page_escaped_on_one_line(client, hook):
    # I-3: a page address can't make a masked link; a title can't add lines
    _send(client, page_url='/works/1[x](https://evil.example/login)',
          page_title='x\nhttps://evil.example/admin?tyokalu=palaute&viesti=5')
    content = hook.calls[0]['json']['content']
    assert '`/works/1[x](https://evil.example/login)`' in content
    assert '\nhttps://evil.example' not in content


def test_replies_have_the_send_limit_too(client, user_h):
    # I-4: the first message and 4 replies are 5 in an hour; the 6th is 429
    fid = _send(client, headers=user_h).get_json()['id']
    for i in range(4):
        assert _entry(client, fid, f'Vastaus numero {i} tähän.',
                      user_h).status_code == 201
    resp = _entry(client, fid, 'Kuudes viesti tunnissa.', user_h)
    assert resp.status_code == 429


@pytest.mark.parametrize('ext', ['.bmp', '.tiff', '.ppm'])
def test_only_jpeg_png_and_webp_are_accepted(client, ext):
    # I-5: other formats OpenCV decodes are refused before decoding
    data = cv2.imencode(ext, np.full((40, 40, 3), 120, np.uint8))[1]
    fid, token = _visitor_message(client)
    resp = _upload(client, fid, data.tobytes(), 'kuva' + ext, token)
    assert resp.status_code == 400
    assert resp.get_json()['msg'] == 'Kuva ei kelpaa.'


def test_webp_is_accepted(client):
    data = cv2.imencode('.webp', np.full((40, 40, 3), 120, np.uint8))[1]
    fid, token = _visitor_message(client)
    assert _upload(client, fid, data.tobytes(), 'k.webp', token)\
        .status_code == 201
