"""
Each plain field of a person: saved with a new person, changed, emptied and
given a wrong value, with what the change log gets. As test_issue_fields.py.

Every test uses a person of its own and deletes it.
"""
import pytest
from sqlalchemy import text

from app.route_helpers import new_session

from .test_change_log import LogWatch
from .test_works import TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD

NAME = 'Kenttätesti, Henkilö'
# column: (value, another value, its name in the change log)
FIELDS = {
    'name': (NAME, NAME + ' 2', 'Nimi'),
    'alt_name': ('Henkilö A', 'Henkilö B', 'Vaihtoehtoinen nimi'),
    'fullname': ('Koko A', 'Koko B', 'Koko nimi'),
    'other_names': ('Muu A', 'Muu B', 'Muut nimet'),
    'first_name': ('Etu A', 'Etu B', 'Etunimi'),
    'last_name': ('Suku A', 'Suku B', 'Sukunimi'),
    'image_src': ('a.jpg', 'b.jpg', 'Kuvan lähde'),
    'dob': (1901, 1902, 'Syntymävuosi'),
    'dod': (1981, 1982, 'Kuolinvuosi'),
    'bio': ('<p>a</p>', '<p>b</p>', 'Biografia'),
    'bio_src': ('Lähde A', 'Lähde B', 'Biografian lähde'),
}
VALUES = {field: values[0] for field, values in FIELDS.items()}


def _stored(person_id):
    session = new_session()
    try:
        return dict(session.execute(text(
            f"SELECT {', '.join(FIELDS)} FROM suomisf.person WHERE id = :id"),
            {'id': person_id}).mappings().one())
    finally:
        session.close()


def _logged(log):
    return [(r['table_name'], r['action'], r['field_name'], r['old_value'])
            for r in log.rows()]


@pytest.fixture
def admin_client(api_client):
    api_client.login(TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD)
    return api_client


@pytest.fixture
def save(admin_client):
    def put(person_id, **fields):
        return admin_client.put('/api/people', data={'data': {
            'id': person_id, **fields}})
    return put


@pytest.fixture
def new_person(admin_client):
    made = []

    def make(**fields):
        response = admin_client.post('/api/people', data={'data': fields})
        assert response.status_code == 201, response.data
        made.append(int(response.data))
        return made[-1]

    yield make
    for person_id in made:
        assert admin_client.delete(
            f'/api/people/{person_id}').status_code == 200


def test_new_person_saves_every_field(new_person):
    log = LogWatch(None)
    assert _stored(new_person(**VALUES)) == VALUES
    assert _logged(log) == [('Henkilö', 'Uusi', '', None)]


def test_new_person_with_only_a_name(new_person):
    """The two other names shown on the site get the name."""
    assert _stored(new_person(name=NAME)) == {
        **dict.fromkeys(FIELDS), 'name': NAME, 'alt_name': NAME,
        'fullname': NAME}


def test_person_saved_unchanged_logs_nothing(new_person, save):
    person_id = new_person(**VALUES)
    log = LogWatch(None)
    assert save(person_id, **VALUES).status_code == 200
    assert _stored(person_id) == VALUES
    assert _logged(log) == []


@pytest.mark.parametrize('field', FIELDS)
def test_person_field_changed_and_emptied(new_person, save, field):
    """Alone in the request: the other fields stay as they are."""
    first, second, label = FIELDS[field]
    person_id = new_person(**VALUES)
    changes = [(second, first), (None, second)]
    for value, old in changes[:1] if field == 'name' else changes:
        log = LogWatch(None)
        assert save(person_id, **{field: value}).status_code == 200
        assert _stored(person_id) == {**VALUES, field: value}
        assert _logged(log) == [('Henkilö', 'Päivitys', label, str(old))]


@pytest.mark.parametrize('field, value', [
    ('name', ''), ('name', 'x' * 251), ('fullname', 'x' * 251),
    ('last_name', 'x' * 151), ('bio_src', 'x' * 101)])
def test_person_wrong_value_saves_nothing(new_person, save, field, value):
    person_id = new_person(**VALUES)
    log = LogWatch(None)
    response = save(person_id, other_names='Muu B', **{field: value})
    assert response.status_code >= 400
    assert _stored(person_id) == VALUES
    assert _logged(log) == []
