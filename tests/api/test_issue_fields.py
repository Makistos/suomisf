"""
Each plain field of an issue: saved with a new issue, changed, emptied and
given a wrong value, with what the change log gets. Written before create
and update were moved to one field table, to hold their behaviour.

Every test uses an issue of its own in a magazine without issues and
deletes it.
"""
import pytest
from sqlalchemy import text

from app.route_helpers import new_session

from .test_change_log import LogWatch, MAGAZINE_ID
from .test_works import TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD

# column: (value, another value, its name in the change log)
FIELDS = {
    'number': (1, 2, 'Numero'),
    'number_extra': ('A', 'B', 'Numeron tarkenne'),
    'cover_number': ('1/2099', '2/2099', 'Numero kannessa'),
    'count': (10, 11, 'Juokseva numero'),
    'year': (2099, 2098, 'Vuosi'),
    'pages': (40, 44, 'Sivuja'),
    'link': ('https://a.invalid', 'https://b.invalid', 'Linkki'),
    'notes': ('<p>a</p>', '<p>b</p>', 'Kommentit'),
    'title': ('Teema', 'Toinen', 'Otsikko'),
    'image_attr': ('a', 'b', 'Kuvan lähde'),
    'image_src': ('a.jpg', 'b.jpg', 'Kuva'),
}
NUMBERS = ('number', 'count', 'year', 'pages')
VALUES = {field: values[0] for field, values in FIELDS.items()}


def _stored(issue_id):
    session = new_session()
    try:
        return dict(session.execute(text(
            f"SELECT {', '.join(FIELDS)} FROM suomisf.issue WHERE id = :id"),
            {'id': issue_id}).mappings().one())
    finally:
        session.close()


@pytest.fixture
def admin_client(api_client):
    api_client.login(TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD)
    return api_client


@pytest.fixture
def new_issue(admin_client):
    made = []

    def make(**fields):
        response = admin_client.post('/api/issues', data={
            'magazine_id': MAGAZINE_ID, **fields})
        assert response.status_code == 201, response.data
        made.append(int(response.data))
        return made[-1]

    yield make
    for issue_id in made:
        assert admin_client.delete(
            f'/api/issues/{issue_id}').status_code == 200


def _logged(log):
    return [(r['table_name'], r['action'], r['field_name'], r['old_value'])
            for r in log.rows()]


def test_new_issue_saves_every_field(new_issue):
    log = LogWatch(None)
    assert _stored(new_issue(**VALUES)) == VALUES
    assert _logged(log) == [('Irtonumero', 'Uusi', '', None)]


def test_new_issue_without_fields(new_issue):
    assert _stored(new_issue()) == dict.fromkeys(FIELDS)


def test_issue_saved_unchanged_logs_nothing(admin_client, new_issue):
    issue_id = new_issue(**VALUES)
    log = LogWatch(None)
    assert admin_client.put('/api/issues', data={
        'id': issue_id, **VALUES}).status_code == 200
    assert _stored(issue_id) == VALUES
    assert _logged(log) == []


@pytest.mark.parametrize('field', FIELDS)
def test_issue_field_changed_and_emptied(admin_client, new_issue, field):
    """Alone in the request: the other fields stay as they are."""
    first, second, label = FIELDS[field]
    issue_id = new_issue(**VALUES)
    for value, old in ((second, first), (None, second)):
        log = LogWatch(None)
        assert admin_client.put('/api/issues', data={
            'id': issue_id, field: value}).status_code == 200
        assert _stored(issue_id) == {**VALUES, field: value}
        assert _logged(log) == [
            ('Irtonumero', 'Päivitys', label, str(old))]


@pytest.mark.parametrize('field, value', [
    *((x, 'abc') for x in NUMBERS), ('number_extra', 'x' * 21),
    ('cover_number', 'x' * 101), ('title', 'x' * 201)])
def test_issue_wrong_value_saves_nothing(admin_client, new_issue, field,
                                         value):
    issue_id = new_issue(**VALUES)
    log = LogWatch(None)
    other = 'link' if field == 'title' else 'title'
    response = admin_client.put('/api/issues', data={
        'id': issue_id, field: value, other: 'https://muu.invalid'})
    assert response.status_code >= 400
    assert _stored(issue_id) == VALUES
    assert _logged(log) == []
