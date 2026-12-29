"""
The article routes (app/api_articles.py): reading an article and its
tags, and adding and removing a tag.

No test reached them before the FastAPI migration
(docs/superpowers/plans/2026-12-28-fastapi-migration.md, Task 3), so
the answers pinned here are today's, including the ones that look
odd: a missing article is 200 with an empty object.

Ids are read from the test database. A test that adds a tag removes
it again.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Iterator

import pytest
from sqlalchemy import select

from app.orm_decl import Article, ArticleTag, Tag
from app.route_helpers import new_session

if TYPE_CHECKING:
    from flask import Flask
    from flask.testing import FlaskClient

TEST_ADMIN = ('Test Admin', 'testadminpass123')
# An id nothing in the database has.
NOWHERE = 999999999

ARTICLE_KEYS = {
    'id', 'title', 'person', 'excerpt', 'author_rel', 'tags', 'issue',
}
TAG_KEYS = {
    'id', 'name', 'description', 'type', 'works', 'articles', 'stories',
}


@pytest.fixture(scope='module')
def admin(client: FlaskClient) -> dict[str, str]:
    """The Authorization header of Test Admin."""
    response = client.post('/api/login', json={
        'username': TEST_ADMIN[0], 'password': TEST_ADMIN[1]})
    assert response.status_code == 200, response.get_data(as_text=True)
    token = response.get_json()['access_token']
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture(scope='module')
def tagged(app: Flask) -> tuple[int, int]:
    """An article with a tag: (article id, tag id)."""
    session = new_session()
    try:
        link = session.query(ArticleTag).order_by(
            ArticleTag.article_id, ArticleTag.tag_id).first()
        assert link, 'the test database has no tagged article'
        return link.article_id, link.tag_id
    finally:
        session.close()


def _remove_link(article_id: int, tag_id: int) -> None:
    session = new_session()
    try:
        session.query(ArticleTag).filter_by(
            article_id=article_id, tag_id=tag_id).delete()
        session.commit()
    finally:
        session.close()


@pytest.fixture
def spare_tag(tagged: tuple[int, int]) -> Iterator[int]:
    """A tag the article does not have. Whatever the test does with
    it, the article is without it again afterwards."""
    article_id, _ = tagged
    session = new_session()
    try:
        taken = select(ArticleTag.tag_id).where(
            ArticleTag.article_id == article_id)
        tag = session.query(Tag).filter(
            Tag.id.notin_(taken)).order_by(Tag.id).first()
        assert tag, 'the article has every tag there is'
        tag_id = tag.id
    finally:
        session.close()
    yield tag_id
    _remove_link(article_id, tag_id)


def _tag_ids(client: FlaskClient, article_id: int) -> list[int]:
    response = client.get(f'/api/articles/{article_id}/tags')
    assert response.status_code == 200, response.get_data(as_text=True)
    return [tag['id'] for tag in response.get_json()]


# ---------------------------------------------------------------------------
# GET /api/articles/<articleid>
# ---------------------------------------------------------------------------

def test_article_is_returned(
    client: FlaskClient, tagged: tuple[int, int]
) -> None:
    article_id, tag_id = tagged
    session = new_session()
    try:
        title = session.query(Article.title).filter_by(
            id=article_id).scalar()
    finally:
        session.close()

    response = client.get(f'/api/articles/{article_id}')

    assert response.status_code == 200, response.get_data(as_text=True)
    article = response.get_json()
    assert set(article) == ARTICLE_KEYS
    assert article['id'] == article_id
    assert article['title'] == title
    assert tag_id in [tag['id'] for tag in article['tags']]


def test_missing_article_is_an_empty_object(client: FlaskClient) -> None:
    response = client.get(f'/api/articles/{NOWHERE}')

    assert response.status_code == 200
    assert response.get_json() == {}


def test_article_with_a_text_id_is_400(client: FlaskClient) -> None:
    response = client.get('/api/articles/abc')

    assert response.status_code == 400
    assert response.get_json() == {
        'msg': 'api_getarticle: Virheellinen tunniste abc.'}


# ---------------------------------------------------------------------------
# GET /api/articles/<articleid>/tags
# ---------------------------------------------------------------------------

def test_article_tags_are_listed(
    client: FlaskClient, tagged: tuple[int, int]
) -> None:
    article_id, tag_id = tagged
    session = new_session()
    try:
        expected = sorted(
            row.tag_id for row in session.query(ArticleTag.tag_id)
            .filter_by(article_id=article_id))
    finally:
        session.close()

    response = client.get(f'/api/articles/{article_id}/tags')

    assert response.status_code == 200, response.get_data(as_text=True)
    tags = response.get_json()
    assert sorted(tag['id'] for tag in tags) == expected
    assert tag_id in expected
    assert all(set(tag) == TAG_KEYS for tag in tags)


def test_tags_of_a_missing_article_are_an_empty_list(
    client: FlaskClient,
) -> None:
    response = client.get(f'/api/articles/{NOWHERE}/tags')

    assert response.status_code == 200
    assert response.get_json() == []


def test_article_tags_with_a_text_id_is_400(client: FlaskClient) -> None:
    response = client.get('/api/articles/abc/tags')

    assert response.status_code == 400
    assert response.get_json() == {
        'msg': 'api_getarticletags: Virheellinen tunniste abc.'}


# ---------------------------------------------------------------------------
# PUT, DELETE /api/articles/<articleid>/tags/<tagid>
# ---------------------------------------------------------------------------

def test_tag_is_added_to_an_article_and_removed(
    client: FlaskClient,
    admin: dict[str, str],
    tagged: tuple[int, int],
    spare_tag: int,
) -> None:
    article_id, _ = tagged
    url = f'/api/articles/{article_id}/tags/{spare_tag}'

    added = client.put(url, headers=admin)

    assert added.status_code == 200, added.get_data(as_text=True)
    assert added.get_json() == ''
    assert spare_tag in _tag_ids(client, article_id)

    removed = client.delete(url, headers=admin)

    assert removed.status_code == 200, removed.get_data(as_text=True)
    assert removed.get_json() == ''
    assert spare_tag not in _tag_ids(client, article_id)


@pytest.mark.parametrize('method', ['put', 'delete'])
@pytest.mark.parametrize(
    'ids', [f'abc/tags/{NOWHERE}', f'{NOWHERE}/tags/abc'])
def test_tagging_with_a_text_id_is_400(
    client: FlaskClient, admin: dict[str, str], method: str, ids: str
) -> None:
    response = getattr(client, method)(
        f'/api/articles/{ids}', headers=admin)

    assert response.status_code == 400
    assert response.get_json() == {'msg': 'Virheellinen tunniste'}


def test_tag_is_not_added_to_a_missing_article(
    client: FlaskClient, admin: dict[str, str], tagged: tuple[int, int]
) -> None:
    _, tag_id = tagged

    response = client.put(
        f'/api/articles/{NOWHERE}/tags/{tag_id}', headers=admin)

    assert response.status_code == 400
    assert response.get_json() == {'msg': 'Artikkelia ei löydy'}


def test_removing_a_tag_the_article_lacks_is_400(
    client: FlaskClient,
    admin: dict[str, str],
    tagged: tuple[int, int],
    spare_tag: int,
) -> None:
    article_id, _ = tagged

    response = client.delete(
        f'/api/articles/{article_id}/tags/{spare_tag}', headers=admin)

    assert response.status_code == 400
    # The message has runs of spaces from a continued string literal;
    # only its beginning is pinned.
    assert response.get_json()['msg'].startswith('Tagia ei löydy')
