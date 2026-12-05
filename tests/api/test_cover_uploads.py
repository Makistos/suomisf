"""
Cover uploads are resized on the server to exactly 500 px high
(app/covers.py, docs/superpowers/specs/2026-12-05-cover-resize-design.md).

conftest points the cover folders at a temporary directory.
"""
import io
import os

import cv2
import pytest

from app import app as flask_app
from app.covers import COVER_HEIGHT
from app.orm_decl import EditionImage, Issue, IssueImage

from .test_admin_roundtrips import (MAGAZINE_ID, _delete_rows, _id_from,
                                    upload_dirs)  # noqa: F401

# Uploads must land in conftest's temporary folders.
pytestmark = pytest.mark.usefixtures('upload_dirs')

EDITION_ID = 86
FIXTURE = os.path.join(os.path.dirname(__file__), '..', 'fixtures',
                       'covers', 'vandermeer_700.jpg')


def _big_jpeg() -> bytes:
    """The real fixture cover enlarged to 1000 px high."""
    source = cv2.imread(FIXTURE)
    height, width = source.shape[:2]
    big = cv2.resize(source, (round(width * 1000 / height), 1000))
    ok, encoded = cv2.imencode('.jpg', big)
    assert ok
    return encoded.tobytes()


def _stored_path(image_src: str) -> str:
    for url_key, folder_key in (('BOOKCOVER_DIR', 'BOOKCOVER_SAVELOC'),
                                ('MAGAZINECOVER_IMG',
                                 'MAGAZINECOVER_SAVELOC')):
        prefix = flask_app.config[url_key]
        if image_src.startswith(prefix):
            return os.path.join(flask_app.config[folder_key],
                                image_src[len(prefix):])
    raise AssertionError(f'unexpected image_src {image_src}')


@pytest.fixture
def admin(client):
    from .test_admin_roundtrips import _login
    return _login(client)


@pytest.fixture
def issue_id(client, admin):
    resp = client.post('/api/issues', headers=admin, json={
        'magazine_id': MAGAZINE_ID, 'number': 9998, 'year': 2099,
        'title': 'Cover resize test'})
    assert resp.status_code in (200, 201), resp.get_json()
    new_id = _id_from(resp)
    yield new_id
    _delete_rows(IssueImage, issue_id=new_id)
    _delete_rows(Issue, id=new_id)


def _edition_images(client):
    return client.get(f'/api/editions/{EDITION_ID}').get_json()['images']


def _upload(client, admin, url, data, name):
    return client.post(url, headers=admin,
                       data={'file': (io.BytesIO(data), name)},
                       content_type='multipart/form-data')


def test_edition_upload_is_500_high(client, admin):
    before = {i['id'] for i in _edition_images(client)}
    resp = _upload(client, admin, f'/api/editions/{EDITION_ID}/images',
                   _big_jpeg(), 'resize-edition.jpg')
    try:
        assert resp.status_code == 200, resp.get_json()
        new = [i for i in _edition_images(client) if i['id'] not in before]
        assert len(new) == 1
        path = _stored_path(new[0]['image_src'])
        assert cv2.imread(path).shape[0] == COVER_HEIGHT
        folder, name = os.path.split(path)
        thumb = os.path.join(folder, 'thumbs',
                             os.path.splitext(name)[0] + '.webp')
        assert os.path.exists(thumb)
    finally:
        _delete_rows(EditionImage, image_src=(
            flask_app.config['BOOKCOVER_DIR'] + 'resize-edition.jpg'))


def test_issue_upload_is_500_high(client, admin, issue_id):
    resp = _upload(client, admin, f'/api/issues/{issue_id}/images',
                   _big_jpeg(), 'resize-issue.jpg')
    assert resp.status_code == 200, resp.get_json()
    images = client.get(f'/api/issues/{issue_id}').get_json()['images']
    assert len(images) == 1
    path = _stored_path(images[0]['image_src'])
    assert cv2.imread(path).shape[0] == COVER_HEIGHT


@pytest.mark.parametrize('kind', ['edition', 'issue'])
def test_unreadable_upload_refused(client, admin, issue_id,
                                   kind):
    if kind == 'edition':
        url = f'/api/editions/{EDITION_ID}/images'
        folder = flask_app.config['BOOKCOVER_SAVELOC']

        def images():
            return _edition_images(client)
    else:
        url = f'/api/issues/{issue_id}/images'
        folder = flask_app.config['MAGAZINECOVER_SAVELOC']

        def images():
            return client.get(f'/api/issues/{issue_id}').get_json()['images']
    files_before = set(os.listdir(folder))
    images_before = images()
    resp = _upload(client, admin, url, b'not an image', 'broken.jpg')
    assert resp.status_code == 400
    assert 'Kuvaa ei voitu lukea' in resp.get_data(as_text=True)
    assert set(os.listdir(folder)) == files_before
    assert images() == images_before


@pytest.mark.parametrize('kind', ['edition', 'issue'])
def test_write_failure_removes_file(client, admin, issue_id,
                                    monkeypatch, kind):
    def fail(_path):
        raise OSError('disk full')
    if kind == 'edition':
        monkeypatch.setattr('app.impl_editions.resize_cover', fail)
        url = f'/api/editions/{EDITION_ID}/images'
        folder = flask_app.config['BOOKCOVER_SAVELOC']

        def images():
            return _edition_images(client)
    else:
        monkeypatch.setattr('app.impl_issues.resize_cover', fail)
        url = f'/api/issues/{issue_id}/images'
        folder = flask_app.config['MAGAZINECOVER_SAVELOC']

        def images():
            return client.get(f'/api/issues/{issue_id}').get_json()['images']
    files_before = set(os.listdir(folder))
    images_before = images()
    resp = _upload(client, admin, url, _big_jpeg(), 'resize-fail.jpg')
    assert resp.status_code == 500
    assert set(os.listdir(folder)) == files_before
    assert images() == images_before
