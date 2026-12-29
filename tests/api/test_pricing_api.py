"""
The pricing routes no test reached before the FastAPI migration
(docs/superpowers/plans/2026-12-28-fastapi-migration.md, Task 3):
searching a shop, fetching price rows, saving them, counting them,
the list of price sources and scraping one address.

No shop is asked. requests.get answers from the pages recorded in
tests/fixtures/html, the ones test_scrapers.py parses, and the
network guard fails a test that tries anything else. Ids are read
from the test database, and rows a test stores are removed again.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Iterator
from urllib.parse import urlencode

import pytest
from sqlalchemy import func, select

from app.orm_decl import (
    AntikvaariPrice,
    Edition,
    PriceSource,
    User,
    UserBook,
    Work,
)
from app.route_helpers import new_session
from tests.support.stubs import recorded_index, replay_recorded_pages

from .test_scrapers import SCRAPED

if TYPE_CHECKING:
    from flask import Flask
    from flask.testing import FlaskClient
    from werkzeug.test import TestResponse

TEST_ADMIN = ('Test Admin', 'testadminpass123')
TEST_USER = ('Test User', 'testpassword123')
# An id nothing in the database has.
NOWHERE = 999999999

QUERY = recorded_index()['query']
PRODUCT_URLS = recorded_index()['product_urls']
# The recorded Antikka page sells a copy of this work.
WORK_TITLE = 'Säätiö'
ANTIKKA = SCRAPED['antikka']

SEARCH_KEYS = {
    'product_id', 'title', 'author', 'year', 'binding', 'url', 'image',
    'available_count',
}
FETCHED_KEYS = {
    'edition_id', 'edition_pubyear', 'edition_version',
    'edition_match_level', 'antikvaari_book_id', 'antikvaari_product_id',
    'antikvaari_product_page_url', 'antikvaari_product_url',
    'antikvaari_product_year', 'antikvaari_product_binding',
    'antikvaari_product_version', 'antikvaari_product_laitos',
    'book_title', 'book_author', 'book_language', 'seller', 'seller_url',
    'date_listed', 'last_updated', 'condition', 'is_library_discard',
    'has_markings', 'missing_dust_cover', 'price', 'match_quality',
    'user_excluded', 'source_id', 'source_name',
}


@dataclass(frozen=True)
class WorkOnSale:
    """The work the recorded Antikka page sells a copy of."""
    id: int
    edition_ids: frozenset[int]


def _login(client: FlaskClient, who: tuple[str, str]) -> dict[str, str]:
    response = client.post(
        '/api/login', json={'username': who[0], 'password': who[1]})
    assert response.status_code == 200, response.get_data(as_text=True)
    token = response.get_json()['access_token']
    return {'Authorization': f'Bearer {token}'}


def _msg(response: TestResponse, status: int) -> str:
    """The message of an error answer with the given status."""
    assert response.status_code == status, response.get_data(as_text=True)
    message: str = response.get_json()['msg']
    return message


@pytest.fixture(scope='module')
def admin(client: FlaskClient) -> dict[str, str]:
    """The Authorization header of Test Admin."""
    return _login(client, TEST_ADMIN)


@pytest.fixture(scope='module')
def user(client: FlaskClient) -> dict[str, str]:
    """The Authorization header of Test User, who is no admin."""
    return _login(client, TEST_USER)


@pytest.fixture
def recorded_web(monkeypatch: pytest.MonkeyPatch) -> None:
    """The shops answer from tests/fixtures/html."""
    replay_recorded_pages(monkeypatch)


@pytest.fixture(scope='module')
def work(app: Flask) -> WorkOnSale:
    session = new_session()
    try:
        found = session.query(Work).filter_by(
            title=WORK_TITLE).order_by(Work.id).first()
        assert found, f'the test database has no work called {WORK_TITLE}'
        return WorkOnSale(
            id=found.id,
            edition_ids=frozenset(e.id for e in found.editions),
        )
    finally:
        session.close()


@pytest.fixture
def unpriced_edition(app: Flask) -> Iterator[int]:
    """An edition without stored prices. The rows a test stores for
    it are removed afterwards."""
    session = new_session()
    try:
        edition = session.query(Edition).filter(
            Edition.id.notin_(select(AntikvaariPrice.edition_id))
        ).order_by(Edition.id).first()
        assert edition, 'every edition of the test database has prices'
        edition_id = edition.id
    finally:
        session.close()
    yield edition_id
    session = new_session()
    try:
        session.query(AntikvaariPrice).filter_by(
            edition_id=edition_id).delete()
        session.commit()
    finally:
        session.close()


@pytest.fixture
def owner_id(unpriced_edition: int) -> Iterator[int]:
    """The id of Test User, who owns the unpriced edition for the
    length of a test."""
    session = new_session()
    try:
        user_id = session.query(User.id).filter_by(
            name=TEST_USER[0]).scalar()
        owned_before = session.query(UserBook).filter_by(
            user_id=user_id, edition_id=unpriced_edition).count() > 0
        if not owned_before:
            session.add(
                UserBook(user_id=user_id, edition_id=unpriced_edition))
            session.commit()
    finally:
        session.close()
    yield user_id
    if owned_before:
        return
    session = new_session()
    try:
        session.query(UserBook).filter_by(
            user_id=user_id, edition_id=unpriced_edition).delete()
        session.commit()
    finally:
        session.close()


def _fetch(
    client: FlaskClient, headers: dict[str, str], work_id: int, body: Any
) -> TestResponse:
    return client.post(
        f'/api/work/{work_id}/antikvaari/fetch', json=body, headers=headers)


@pytest.fixture
def fetched_rows(
    client: FlaskClient,
    admin: dict[str, str],
    recorded_web: None,
    work: WorkOnSale,
) -> list[dict[str, Any]]:
    """Price rows as the fetch route hands them to the frontend, which
    sends the chosen ones to the save route."""
    response = _fetch(client, admin, work.id, {
        'product_urls': [PRODUCT_URLS['antikka']], 'source': 'Antikka'})
    assert response.status_code == 200, response.get_data(as_text=True)
    rows: list[dict[str, Any]] = response.get_json()
    return rows


def _for_edition(
    rows: list[dict[str, Any]], edition_id: int
) -> list[dict[str, Any]]:
    """The rows as the frontend sends them when they are saved for
    this edition."""
    return [{**row, 'edition_id': edition_id} for row in rows]


def _count(client: FlaskClient, edition_id: int) -> int:
    response = client.get(
        f'/api/edition/{edition_id}/antikvaari/prices/count')
    assert response.status_code == 200, response.get_data(as_text=True)
    body = response.get_json()
    assert set(body) == {'count'}
    count: int = body['count']
    return count


# ---------------------------------------------------------------------------
# GET /api/antikvaari/search
# ---------------------------------------------------------------------------

def _search(
    client: FlaskClient, headers: dict[str, str], **query: str
) -> TestResponse:
    return client.get(
        '/api/antikvaari/search?' + urlencode(query), headers=headers)


def test_search_asks_antikvaari_by_default(
    client: FlaskClient, admin: dict[str, str], recorded_web: None
) -> None:
    response = _search(client, admin, q=QUERY)

    assert response.status_code == 200, response.get_data(as_text=True)
    rows = response.get_json()
    assert PRODUCT_URLS['antikvaari'] in [row['url'] for row in rows]
    assert all(set(row) == SEARCH_KEYS for row in rows)


def test_search_asks_the_named_source(
    client: FlaskClient, admin: dict[str, str], recorded_web: None
) -> None:
    response = _search(client, admin, q=QUERY, source='Antikka')

    assert response.status_code == 200, response.get_data(as_text=True)
    rows = response.get_json()
    assert PRODUCT_URLS['antikka'] in [row['url'] for row in rows]
    # A shop that sells single copies says the price in the search.
    assert all(set(row) == SEARCH_KEYS | {'price'} for row in rows)


@pytest.mark.parametrize('query', [{}, {'q': ' '}], ids=['none', 'blank'])
def test_search_without_a_query_is_400(
    client: FlaskClient, admin: dict[str, str], query: dict[str, str]
) -> None:
    response = _search(client, admin, **query)

    assert _msg(response, 400) == "Pakollinen parametri 'q' puuttuu."


def test_search_of_a_source_that_cannot_search_is_400(
    client: FlaskClient, admin: dict[str, str]
) -> None:
    response = _search(client, admin, q=QUERY, source='Huuto.net')

    assert _msg(response, 400) == 'Lähde ei tue hakua'


# ---------------------------------------------------------------------------
# POST /api/work/<work_id>/antikvaari/fetch
# ---------------------------------------------------------------------------

def test_fetch_returns_a_row_for_each_address(
    fetched_rows: list[dict[str, Any]], work: WorkOnSale
) -> None:
    assert len(fetched_rows) == 1
    row = fetched_rows[0]
    assert set(row) == FETCHED_KEYS
    assert row['edition_id'] in work.edition_ids
    assert row['antikvaari_product_url'] == PRODUCT_URLS['antikka']
    assert row['antikvaari_book_id'] == ANTIKKA['book_id']
    assert row['antikvaari_product_year'] == ANTIKKA['year']
    assert row['antikvaari_product_version'] == ANTIKKA['version']
    assert row['antikvaari_product_binding'] == ANTIKKA['binding']
    assert row['book_title'] == ANTIKKA['title']
    assert row['condition'] == ANTIKKA['condition']
    assert row['price'] == ANTIKKA['price']
    assert row['seller'] == ANTIKKA['seller']
    assert row['source_id'] == ANTIKKA['source_id']
    assert row['source_name'] == ANTIKKA['source_name']


def test_fetch_without_addresses_is_400(
    client: FlaskClient, admin: dict[str, str], work: WorkOnSale
) -> None:
    response = _fetch(client, admin, work.id, {'product_urls': []})

    assert _msg(response, 400) == (
        "Virheellinen pyyntö: 'product_urls' must be a non-empty list")


def test_fetch_from_a_source_that_cannot_fetch_is_400(
    client: FlaskClient, admin: dict[str, str], work: WorkOnSale
) -> None:
    response = _fetch(client, admin, work.id, {
        'product_urls': [PRODUCT_URLS['antikka']], 'source': 'Huuto.net'})

    assert _msg(response, 400) == 'Lähde ei tue hintojen hakua'


def test_fetch_for_a_missing_work_is_404(
    client: FlaskClient, admin: dict[str, str], recorded_web: None
) -> None:
    response = _fetch(client, admin, NOWHERE, {
        'product_urls': [PRODUCT_URLS['antikka']], 'source': 'Antikka'})

    assert _msg(response, 404) == 'Work not found'


# ---------------------------------------------------------------------------
# POST /api/edition/<edition_id>/antikvaari/prices
# GET  /api/edition/<edition_id>/antikvaari/prices/count
# ---------------------------------------------------------------------------

def test_fetched_rows_are_saved_once(
    client: FlaskClient,
    admin: dict[str, str],
    fetched_rows: list[dict[str, Any]],
    unpriced_edition: int,
) -> None:
    url = f'/api/edition/{unpriced_edition}/antikvaari/prices'
    rows = _for_edition(fetched_rows, unpriced_edition)
    assert _count(client, unpriced_edition) == 0

    first = client.post(url, json=rows, headers=admin)

    assert first.status_code == 200, first.get_data(as_text=True)
    body = first.get_json()
    assert set(body) == {'saved', 'skipped', 'rows'}
    assert (body['saved'], body['skipped']) == (1, 0)
    assert [(row['status'], row['reason']) for row in body['rows']] == [
        ('saved', None)]
    assert _count(client, unpriced_edition) == 1

    again = client.post(url, json=rows, headers=admin)

    assert again.status_code == 200, again.get_data(as_text=True)
    body = again.get_json()
    assert (body['saved'], body['skipped']) == (0, 1)
    assert [(row['status'], row['reason']) for row in body['rows']] == [
        ('skipped', 'unchanged')]
    assert _count(client, unpriced_edition) == 1


def test_owner_of_the_edition_saves_rows(
    client: FlaskClient,
    user: dict[str, str],
    fetched_rows: list[dict[str, Any]],
    unpriced_edition: int,
    owner_id: int,
) -> None:
    response = client.post(
        f'/api/edition/{unpriced_edition}/antikvaari/prices',
        json=_for_edition(fetched_rows, unpriced_edition), headers=user)

    assert response.status_code == 200, response.get_data(as_text=True)
    assert response.get_json()['saved'] == 1
    session = new_session()
    try:
        stored = session.query(AntikvaariPrice).filter_by(
            edition_id=unpriced_edition).one()
        assert stored.user_id == owner_id
        assert stored.antikvaari_book_id == ANTIKKA['book_id']
        assert float(stored.price) == ANTIKKA['price']
        assert stored.condition == ANTIKKA['condition']
        assert stored.source_id == ANTIKKA['source_id']
        assert stored.url == PRODUCT_URLS['antikka']
    finally:
        session.close()


def test_saving_something_else_than_a_list_is_400(
    client: FlaskClient, admin: dict[str, str], unpriced_edition: int
) -> None:
    response = client.post(
        f'/api/edition/{unpriced_edition}/antikvaari/prices',
        json={'rows': []}, headers=admin)

    assert _msg(response, 400) == (
        'Virheellinen pyyntö: body must be a JSON array')
    assert _count(client, unpriced_edition) == 0


def test_saving_for_a_missing_edition_is_404(
    client: FlaskClient,
    admin: dict[str, str],
    fetched_rows: list[dict[str, Any]],
) -> None:
    response = client.post(
        f'/api/edition/{NOWHERE}/antikvaari/prices',
        json=_for_edition(fetched_rows, NOWHERE), headers=admin)

    assert _msg(response, 404) == 'Edition not found'


def test_count_is_the_number_of_stored_rows(
    client: FlaskClient, app: Flask
) -> None:
    session = new_session()
    try:
        priced = session.query(
            AntikvaariPrice.edition_id, func.count()
        ).group_by(AntikvaariPrice.edition_id).order_by(
            AntikvaariPrice.edition_id).first()
    finally:
        session.close()
    assert priced, 'the test database has no stored prices'
    edition_id, stored = priced

    assert stored > 0
    assert _count(client, edition_id) == stored


def test_count_for_a_missing_edition_is_zero(client: FlaskClient) -> None:
    assert _count(client, NOWHERE) == 0


# ---------------------------------------------------------------------------
# GET /api/price-sources
# ---------------------------------------------------------------------------

def test_price_sources_say_what_each_can_do(
    client: FlaskClient, user: dict[str, str]
) -> None:
    session = new_session()
    try:
        stored = [
            (source.id, source.name) for source in
            session.query(PriceSource).order_by(PriceSource.id)]
    finally:
        session.close()

    response = client.get('/api/price-sources', headers=user)

    assert response.status_code == 200, response.get_data(as_text=True)
    sources = response.get_json()
    assert [(source['id'], source['name']) for source in sources] == stored
    assert all(
        set(source) == {'id', 'name', 'has_search', 'has_fetch'}
        for source in sources)
    can = {
        source['name']: (source['has_search'], source['has_fetch'])
        for source in sources}
    assert can['Antikvaari'] == (True, True)
    # Listed for prices entered by hand; nothing fetches from it.
    assert can['Huuto.net'] == (False, False)


# ---------------------------------------------------------------------------
# POST /api/prices/scrape-url
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('shop', sorted(SCRAPED))
def test_scrape_url_returns_the_parsed_page(
    client: FlaskClient, user: dict[str, str], recorded_web: None, shop: str
) -> None:
    response = client.post(
        '/api/prices/scrape-url', json={'url': PRODUCT_URLS[shop]},
        headers=user)

    assert response.status_code == 200, response.get_data(as_text=True)
    row = response.get_json()
    # Where the page shows no date it is the day of the scrape.
    assert row.pop('last_updated')
    assert row == SCRAPED[shop]


@pytest.mark.parametrize('body', [{}, {'url': '  '}], ids=['none', 'blank'])
def test_scrape_url_without_an_address_is_400(
    client: FlaskClient, user: dict[str, str], body: dict[str, str]
) -> None:
    response = client.post(
        '/api/prices/scrape-url', json=body, headers=user)

    assert _msg(response, 400) == 'url required'


def test_scrape_url_of_an_unknown_shop_is_400(
    client: FlaskClient, user: dict[str, str], recorded_web: None
) -> None:
    response = client.post(
        '/api/prices/scrape-url',
        json={'url': 'https://example.invalid/kirja/1'}, headers=user)

    assert _msg(response, 400) == 'Tunnistamaton lähde'
