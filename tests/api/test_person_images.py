"""
SuomiSF API Person Image Tests

Tests for POST /api/person/<personid>/images (store an image) and
GET /api/person/<personid>/images (candidates from Wikimedia Commons;
the search itself is stubbed, so nothing leaves the machine).

Note: Run tests/scripts/setup_test_db.py before running these tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from app.impl_wikimedia import WikiImageInfo
from app.orm_decl import PersonImage
from app.route_helpers import new_session
from tests.support.stubs import patch_in_route_modules

from .base_test import BaseAPITest
from .test_works import TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD

if TYPE_CHECKING:
    from flask.testing import FlaskClient


# -------------------------------------------------------------------
# Shared fixtures
# -------------------------------------------------------------------

@pytest.fixture
def admin_client(api_client):
    """Get an API client logged in as admin."""
    api_client.login(TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD)
    return api_client


@pytest.fixture(autouse=True)
def restore_person_images(app):
    """Adding an image replaces the person's existing one. Put person 1's
    original image rows back after each test, so later tests and snapshot
    regeneration see the database as cloned."""
    session = new_session()
    try:
        saved = [(i.id, i.src, i.attr, i.license) for i in
                 session.query(PersonImage).filter_by(person_id=EXISTING_PERSON_ID)]
    finally:
        session.close()
    yield
    session = new_session()
    try:
        session.query(PersonImage).filter_by(person_id=EXISTING_PERSON_ID).delete()
        for image_id, src, attr, license_ in saved:
            session.add(PersonImage(id=image_id, person_id=EXISTING_PERSON_ID,
                                    src=src, attr=attr, license=license_))
        session.commit()
    finally:
        session.close()


# -------------------------------------------------------------------
# Test data
# -------------------------------------------------------------------

# Person 1 is assumed to exist in the test DB
EXISTING_PERSON_ID = 1

NONEXISTENT_PERSON_ID = 999999999

IMAGE_SRC = 'https://example.com/image.jpg'
IMAGE_ATTR = 'Example attribution'
IMAGE_LICENSE = 'CC BY 4.0'


# -------------------------------------------------------------------
# Tests
# -------------------------------------------------------------------

class TestPersonImageAdd(BaseAPITest):
    """Tests for POST /api/person/<personid>/images."""

    def test_add_image_returns_201(self, admin_client):
        """POST /api/person/<id>/images returns 201 on success."""
        response = admin_client.post(
            f'/api/person/{EXISTING_PERSON_ID}/images',
            data={
                'src': IMAGE_SRC,
                'attr': IMAGE_ATTR,
                'license': IMAGE_LICENSE,
            }
        )
        response.assert_status(201)

    def test_add_image_returns_new_id(self, admin_client):
        """POST /api/person/<id>/images returns the new image id."""
        response = admin_client.post(
            f'/api/person/{EXISTING_PERSON_ID}/images',
            data={'src': IMAGE_SRC}
        )
        response.assert_status(201)
        data = response.data
        assert data is not None
        image_id = int(data)
        assert image_id > 0

    def test_add_image_optional_fields_omitted(self, admin_client):
        """POST without attr and license still succeeds."""
        response = admin_client.post(
            f'/api/person/{EXISTING_PERSON_ID}/images',
            data={'src': IMAGE_SRC}
        )
        response.assert_status(201)

    def test_add_multiple_images_same_person(self, admin_client):
        """Multiple images can be added for the same person."""
        resp1 = admin_client.post(
            f'/api/person/{EXISTING_PERSON_ID}/images',
            data={'src': IMAGE_SRC + '?v=1'}
        )
        resp2 = admin_client.post(
            f'/api/person/{EXISTING_PERSON_ID}/images',
            data={'src': IMAGE_SRC + '?v=2'}
        )
        resp1.assert_status(201)
        resp2.assert_status(201)
        id1 = int(resp1.data)
        id2 = int(resp2.data)
        assert id1 != id2

    def test_add_image_missing_src_returns_400(self, admin_client):
        """POST without src returns 400."""
        response = admin_client.post(
            f'/api/person/{EXISTING_PERSON_ID}/images',
            data={'attr': IMAGE_ATTR}
        )
        response.assert_status(400)

    def test_add_image_nonexistent_person_returns_400(
            self, admin_client):
        """POST for non-existent person returns 400."""
        response = admin_client.post(
            f'/api/person/{NONEXISTENT_PERSON_ID}/images',
            data={'src': IMAGE_SRC}
        )
        response.assert_status(400)

    def test_add_image_invalid_person_id_returns_400(
            self, admin_client):
        """POST with non-integer person id returns 400."""
        response = admin_client.post(
            '/api/person/notanid/images',
            data={'src': IMAGE_SRC}
        )
        response.assert_status(400)


# -------------------------------------------------------------------
# GET /api/person/<personid>/images (Wikimedia Commons)
# -------------------------------------------------------------------

# What the route answers for the image of the stub below.
WIKIMEDIA_IMAGE = {
    'url': 'https://upload.wikimedia.org/wikipedia/commons/a/ab/Person.jpg',
    'description_url': 'https://commons.wikimedia.org/wiki/File:Person.jpg',
    'credit': 'A Photographer',
    'license': 'CC BY-SA 4.0',
    'score': 14,
    'dimensions': {'width': 800, 'height': 1200},
    'scoring': {'name': 10, 'portrait': 2, 'size': 2},
}


@dataclass
class ImageSearch:
    """Stands in for find_person_images of app/impl_wikimedia.py: a
    coroutine with a hand-made answer, which remembers what it was
    asked."""
    images: list[WikiImageInfo]
    asked: list[tuple[str, int]] = field(default_factory=list)

    async def find(self, personid: object, limit: int) -> list[WikiImageInfo]:
        self.asked.append((str(personid), limit))
        return self.images[0:limit]


@pytest.fixture
def image_search(monkeypatch: pytest.MonkeyPatch) -> ImageSearch:
    """Wikimedia is not asked: the route gets one hand-made image."""
    image = WikiImageInfo(
        url=WIKIMEDIA_IMAGE['url'],
        description_url=WIKIMEDIA_IMAGE['description_url'],
        credit=WIKIMEDIA_IMAGE['credit'],
        license=WIKIMEDIA_IMAGE['license'],
        dimensions=dict(WIKIMEDIA_IMAGE['dimensions']),
    )
    image.score = WIKIMEDIA_IMAGE['score']
    image.scoring = dict(WIKIMEDIA_IMAGE['scoring'])
    search = ImageSearch(images=[image])
    # The route module binds the name at import; see stubs.py.
    patch_in_route_modules(
        monkeypatch, 'wikimedia', 'find_person_images', search.find)
    return search


class TestPersonImagesFromWikimedia:
    """Tests for GET /api/person/<personid>/images."""

    URL = f'/api/person/{EXISTING_PERSON_ID}/images'

    def test_person_images_from_wikimedia(
        self, client: FlaskClient, image_search: ImageSearch
    ) -> None:
        response = client.get(self.URL + '?limit=5')

        assert response.status_code == 200, response.get_data(as_text=True)
        assert response.get_json() == [WIKIMEDIA_IMAGE]
        assert image_search.asked == [(str(EXISTING_PERSON_ID), 5)]

    def test_limit_is_20_when_not_given(
        self, client: FlaskClient, image_search: ImageSearch
    ) -> None:
        response = client.get(self.URL)

        assert response.status_code == 200, response.get_data(as_text=True)
        assert response.get_json() == [WIKIMEDIA_IMAGE]
        assert image_search.asked == [(str(EXISTING_PERSON_ID), 20)]

    def test_limit_that_is_no_number_is_ignored(
        self, client: FlaskClient, image_search: ImageSearch
    ) -> None:
        # The main error of the route: it is logged, not answered.
        response = client.get(self.URL + '?limit=abc')

        assert response.status_code == 200, response.get_data(as_text=True)
        assert response.get_json() == [WIKIMEDIA_IMAGE]
        assert image_search.asked == [(str(EXISTING_PERSON_ID), 20)]
