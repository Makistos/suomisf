"""
Every change to the catalogue leaves a row in the change log (suomisf.log)
saying who changed what and when.

Each test makes a change through the API and checks the log rows written
since it started: the table, the row id, the action, the field and that
the user and date are set. Everything a test creates is removed afterwards.
"""
import os
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.orm_decl import (Bookseries, Magazine, Person, PersonLink,
                          Publisher, PublisherLink, Pubseries, ShortStory,
                          Tag, TagImportReplace, User)
from app.route_helpers import new_session

from .test_works import TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD

NAME = 'Lokitesti'
PERSON_ID = 1
WORK_ID = 1
MAGAZINE_ID = 12
EDITION_ID = 86


@pytest.fixture
def admin_client(api_client):
    api_client.login(TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD)
    return api_client


@pytest.fixture
def admin_id(app):  # pylint: disable=unused-argument
    session = new_session()
    try:
        return session.query(User.id)\
            .filter(User.name == TEST_ADMIN_NAME).scalar()
    finally:
        session.close()


class LogWatch:
    """The log rows written after the watch was started."""

    def __init__(self, user_id):
        self.user_id = user_id
        self.start = self._max_id()

    @staticmethod
    def _max_id():
        session = new_session()
        try:
            return session.execute(text(
                'SELECT coalesce(max(id), 0) FROM suomisf.log')).scalar()
        finally:
            session.close()

    def rows(self):
        session = new_session()
        try:
            return session.execute(text(
                'SELECT table_name, table_id, action, field_name, user_id,'
                ' date, old_value FROM suomisf.log WHERE id > :start'
                ' ORDER BY id'), {'start': self.start}).mappings().all()
        finally:
            session.close()

    def find(self, table, action, field=None, table_id=None):
        """The new row matching the arguments; checks who and when."""
        for row in self.rows():
            if (row['table_name'] == table and row['action'] == action
                    and (field is None or row['field_name'] == field)
                    and (table_id is None or row['table_id'] == table_id)):
                assert row['user_id'] == self.user_id
                age = datetime.now(timezone.utc) - row['date']
                assert timedelta(0) <= age < timedelta(minutes=5)
                return row
        raise AssertionError(
            f'No log row {table} {action} {field} {table_id}:'
            f' {[dict(r) for r in self.rows()]}')


@pytest.fixture
def watch(admin_id):
    return lambda: LogWatch(admin_id)


def _id(response):
    body = response.data
    if isinstance(body, dict):
        body = body.get('id', body.get('response'))
    return int(body)


def _delete_by(model, **filters):
    session = new_session()
    try:
        session.query(model).filter_by(**filters).delete()
        session.commit()
    finally:
        session.close()


def _count_by(model, **filters):
    session = new_session()
    try:
        return session.query(model).filter_by(**filters).count()
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Publishers and series
# ---------------------------------------------------------------------------

def test_publisher_create_update_delete(admin_client, watch):
    try:
        log = watch()
        response = admin_client.post('/api/publishers', data={'data': {
            'name': NAME, 'fullname': NAME + ' Oy', 'links': []}})
        assert response.status_code == 201, response.data
        pub_id = _id(response)
        log.find('Kustantaja', 'Uusi', table_id=pub_id)

        log = watch()
        assert admin_client.put('/api/publishers', data={'data': {
            'id': pub_id, 'name': NAME,
            'fullname': NAME + ' Ab'}}).status_code == 200
        log.find('Kustantaja', 'Päivitys', 'Koko nimi', pub_id)

        log = watch()
        assert admin_client.delete(
            f'/api/publishers/{pub_id}').status_code == 200
        log.find('Kustantaja', 'Poisto', table_id=pub_id)
    finally:
        _delete_by(Publisher, name=NAME)


def test_bookseries_create_update(admin_client, watch):
    try:
        log = watch()
        response = admin_client.post('/api/bookseries', data={'data': {
            'name': NAME, 'orig_name': None, 'important': False,
            'description': None, 'partof': None}})
        assert response.status_code == 201, response.data
        series_id = _id(response)
        log.find('Kirjasarja', 'Uusi', table_id=series_id)

        log = watch()
        assert admin_client.put('/api/bookseries', data={'data': {
            'id': series_id, 'name': NAME, 'orig_name': 'Muutettu',
            'important': False, 'description': None,
            'partof': None}}).status_code == 200
        log.find('Kirjasarja', 'Päivitys', table_id=series_id)

        log = watch()
        assert admin_client.delete(
            f'/api/bookseries/{series_id}').status_code == 200
        log.find('Kirjasarja', 'Poisto', table_id=series_id)
    finally:
        _delete_by(Bookseries, name=NAME)


def test_pubseries_update_delete(admin_client, watch):
    # POST /api/pubseries can't create one (it never sets the required
    # publisher), so make it directly.
    session = new_session()
    try:
        series = Pubseries(name=NAME, publisher_id=1)
        session.add(series)
        session.commit()
        series_id = series.id
    finally:
        session.close()
    try:
        log = watch()
        assert admin_client.put('/api/pubseries', data={'data': {
            'id': series_id, 'name': NAME,
            'description': 'Muutettu'}}).status_code == 200
        log.find('Julkaisusarja', 'Päivitys', 'Kuvaus', series_id)

        log = watch()
        assert admin_client.delete(
            f'/api/pubseries/{series_id}').status_code == 200
        log.find('Julkaisusarja', 'Poisto', table_id=series_id)
    finally:
        _delete_by(Pubseries, name=NAME)


# ---------------------------------------------------------------------------
# Magazines
# ---------------------------------------------------------------------------

def test_magazine_create_update_delete(admin_client, watch):
    try:
        log = watch()
        response = admin_client.post('/api/magazines', data={'data': {
            'name': NAME, 'publisher': None, 'type': {'id': 1}}})
        assert response.status_code == 201, response.data
        magazine_id = _id(response)
        log.find('Lehti', 'Uusi', table_id=magazine_id)

        log = watch()
        assert admin_client.put('/api/magazines', data={'data': {
            'id': magazine_id, 'name': NAME, 'publisher': None,
            'issn': '1234-5678', 'type': {'id': 1}}}).status_code == 200
        log.find('Lehti', 'Päivitys', 'ISSN', magazine_id)

        log = watch()
        assert admin_client.delete(
            f'/api/magazines/{magazine_id}').status_code == 200
        log.find('Lehti', 'Poisto', table_id=magazine_id)
    finally:
        _delete_by(Magazine, name=NAME)


# ---------------------------------------------------------------------------
# People and stories
# ---------------------------------------------------------------------------

def test_person_create_delete(admin_client, watch):
    try:
        log = watch()
        response = admin_client.post('/api/people', data={'data': {
            'name': NAME, 'alt_name': NAME, 'fullname': NAME}})
        assert response.status_code == 201, response.data
        person_id = _id(response)
        log.find('Henkilö', 'Uusi', table_id=person_id)

        log = watch()
        assert admin_client.delete(
            f'/api/people/{person_id}').status_code == 200
        log.find('Henkilö', 'Poisto', table_id=person_id)
    finally:
        _delete_by(Person, name=NAME)


def _story_payload(contributor):
    return {'data': {
        'title': NAME, 'orig_title': NAME, 'pubyear': 2099,
        'type': {'id': 1}, 'genres': [], 'tags': [],
        'contributors': [{'person': contributor, 'role': {'id': 1},
                          'description': None}]}}


def test_story_create_with_new_person_delete(admin_client, watch):
    """A person typed by name into a contributor field is created, and
    that is logged too."""
    new_person = NAME + ' Kirjoittaja'
    try:
        log = watch()
        response = admin_client.post('/api/shorts',
                                     data=_story_payload(new_person))
        assert response.status_code == 201, response.data
        story_id = _id(response)
        log.find('Novelli', 'Uusi', table_id=story_id)
        log.find('Henkilö', 'Uusi')

        log = watch()
        assert admin_client.delete(
            f'/api/shorts/{story_id}').status_code == 200
        log.find('Novelli', 'Poisto', table_id=story_id)
    finally:
        _delete_by(ShortStory, title=NAME)
        _delete_by(Person, name=new_person)


def test_person_link_add(admin_client, watch):
    link = 'https://example.invalid/lokitesti'
    try:
        log = watch()
        response = admin_client.post(f'/api/person/{PERSON_ID}/links',
                                     data={'link': link,
                                           'description': NAME})
        assert response.status_code == 201, response.data
        row = log.find('Henkilö', 'Päivitys', 'Linkit', PERSON_ID)
        assert row['old_value'] == 'Lisätty: ' + link
    finally:
        _delete_by(PersonLink, person_id=PERSON_ID, link=link)


# ---------------------------------------------------------------------------
# Tags
# ---------------------------------------------------------------------------

@pytest.fixture
def new_tags(app):  # pylint: disable=unused-argument
    names = [NAME + ' a', NAME + ' b']
    yield names
    session = new_session()
    try:
        # A merge records the removed tag's name as a replacement for the
        # kept one; drop those rows first or the tag can't be deleted.
        session.query(TagImportReplace).filter(
            TagImportReplace.tag_id.in_(
                session.query(Tag.id).filter(Tag.name.in_(names)))
        ).delete(synchronize_session=False)
        session.commit()
    finally:
        session.close()
    for name in names:
        _delete_by(Tag, name=name)


def _create_tag(client, name):
    response = client.post('/api/tags', data={'data': {'name': name}})
    assert response.status_code == 201, response.data
    return _id(response)


def test_tag_create_update_delete(admin_client, watch, new_tags):
    log = watch()
    tag_id = _create_tag(admin_client, new_tags[0])
    log.find('Asiasana', 'Uusi', table_id=tag_id)

    log = watch()
    assert admin_client.put('/api/tags', data={
        'id': tag_id, 'name': new_tags[1], 'type': {'id': 1},
        'description': None}).status_code == 200
    row = log.find('Asiasana', 'Päivitys', 'Nimi', tag_id)
    assert row['old_value'] == new_tags[0]

    log = watch()
    assert admin_client.delete(f'/api/tags/{tag_id}').status_code == 200
    log.find('Asiasana', 'Poisto', table_id=tag_id)


def test_tag_merge_keeps_links(admin_client, watch, new_tags):
    """Merging moves the removed tag's people and works to the kept tag
    (it used to change the person id instead of the tag id) and logs it."""
    keep = _create_tag(admin_client, new_tags[0])
    remove = _create_tag(admin_client, new_tags[1])
    try:
        assert admin_client.put(
            f'/api/person/{PERSON_ID}/tags/{remove}').status_code == 200
        assert admin_client.put(
            f'/api/work/{WORK_ID}/tags/{remove}').status_code == 200

        log = watch()
        assert admin_client.post(
            f'/api/tags/{keep}/merge/{remove}').status_code == 200
        log.find('Asiasana', 'Päivitys', 'Yhdistetty', keep)
        log.find('Asiasana', 'Poisto', table_id=remove)

        session = new_session()
        try:
            for table, column, item in (('persontag', 'person_id', PERSON_ID),
                                        ('worktag', 'work_id', WORK_ID)):
                tags = session.execute(text(
                    f'SELECT tag_id FROM suomisf.{table}'
                    f' WHERE {column} = :item'), {'item': item}).scalars()
                assert keep in list(tags), table
        finally:
            session.close()
    finally:
        admin_client.delete(f'/api/person/{PERSON_ID}/tags/{keep}')
        admin_client.delete(f'/api/work/{WORK_ID}/tags/{keep}')
        admin_client.delete(f'/api/person/{PERSON_ID}/tags/{remove}')
        admin_client.delete(f'/api/work/{WORK_ID}/tags/{remove}')


@pytest.fixture
def story_id(admin_client):
    response = admin_client.post('/api/shorts',
                                 data=_story_payload({'id': PERSON_ID}))
    assert response.status_code == 201, response.data
    story = _id(response)
    yield story
    admin_client.delete(f'/api/shorts/{story}')
    _delete_by(ShortStory, title=NAME)


def test_tag_add_and_remove(admin_client, watch, new_tags, story_id):
    tag_id = _create_tag(admin_client, new_tags[0])
    targets = [('work', WORK_ID, 'Teos'), ('person', PERSON_ID, 'Henkilö'),
               ('story', story_id, 'Novelli'),
               ('issue', 1, 'Irtonumero')]
    for kind, item_id, table in targets:
        url = f'/api/{kind}/{item_id}/tags/{tag_id}'
        log = watch()
        assert admin_client.put(url).status_code == 200, url
        row = log.find(table, 'Päivitys', 'Asiasanat', item_id)
        assert row['old_value'] == 'Lisätty: ' + new_tags[0]

        log = watch()
        assert admin_client.delete(url).status_code == 200, url
        row = log.find(table, 'Päivitys', 'Asiasanat', item_id)
        assert row['old_value'] == 'Poistettu: ' + new_tags[0]
    admin_client.delete(f'/api/tags/{tag_id}')


# ---------------------------------------------------------------------------
# Story lists
# ---------------------------------------------------------------------------

def test_edition_story_list(admin_client, watch, story_id):
    url = f'/api/editions/{EDITION_ID}/shorts'
    old = [s['id'] for s in admin_client.get(url).data]
    try:
        log = watch()
        assert admin_client.put(url, data=old + [story_id]).status_code == 200
        log.find('Painos', 'Päivitys', 'Novellit', EDITION_ID)

        log = watch()
        assert admin_client.put(url, data=old + [story_id]).status_code == 200
        assert log.rows() == [], 'an unchanged list is not logged'
    finally:
        admin_client.put(url, data=old)


def test_issue_story_list(admin_client, watch, story_id):
    issue_id = 1
    old = [s['id'] for s in
           admin_client.get(f'/api/issues/{issue_id}/shorts').data]
    try:
        log = watch()
        assert admin_client.put('/api/issues/shorts', data={
            'issue_id': issue_id,
            'shorts': old + [story_id]}).status_code == 200
        log.find('Irtonumero', 'Päivitys', 'Novellit', issue_id)
    finally:
        admin_client.put('/api/issues/shorts', data={
            'issue_id': issue_id, 'shorts': old})


# ---------------------------------------------------------------------------
# Works and awards
# ---------------------------------------------------------------------------

def test_work_create_logs_first_edition_and_awards(admin_client, watch):
    log = watch()
    response = admin_client.post('/api/works', data={'data': {
        'title': NAME, 'pubyear': 2099, 'work_type': {'id': 1},
        'contributions': [{'person': {'id': PERSON_ID}, 'role': {'id': 1}}],
        'genres': [], 'links': []}})
    assert response.status_code == 201, response.data
    work_id = _id(response)
    try:
        log.find('Teos', 'Uusi', table_id=work_id)
        edition_id = admin_client.get(
            f'/api/works/{work_id}').data['editions'][0]['id']
        log.find('Painos', 'Uusi', table_id=edition_id)

        session = new_session()
        try:
            award_id, category_id = session.execute(text(
                'SELECT ac.award_id, ac.category_id'
                ' FROM suomisf.awardcategories ac'
                ' JOIN suomisf.awardcategory c ON c.id = ac.category_id'
                ' WHERE c.type = 1 LIMIT 1')).one()
        finally:
            session.close()
        entry = {'id': 0, 'year': 2099, 'award': {'id': award_id},
                 'category': {'id': category_id}, 'work': {'id': work_id},
                 'person': {'id': 0}, 'story': {'id': 0}}
        log = watch()
        assert admin_client.post('/api/awarded', data={
            'id': work_id, 'type': 1, 'awards': [entry]}).status_code == 200
        row = log.find('Teos', 'Päivitys', 'Palkinnot', work_id)
        assert row['old_value'] == ''

        log = watch()
        assert admin_client.post('/api/awarded', data={
            'id': work_id, 'type': 1, 'awards': []}).status_code == 200
        row = log.find('Teos', 'Päivitys', 'Palkinnot', work_id)
        assert '2099' in row['old_value']
    finally:
        admin_client.post('/api/awarded', data={'id': work_id, 'type': 1,
                                                'awards': []})
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200


def _new_work(admin_client):
    response = admin_client.post('/api/works', data={'data': {
        'title': NAME, 'pubyear': 2099, 'work_type': {'id': 1},
        'contributions': [{'person': {'id': PERSON_ID}, 'role': {'id': 1}}],
        'genres': [], 'links': []}})
    assert response.status_code == 201, response.data
    return _id(response)


def test_omnibus_parts(admin_client, watch):
    work_id = _new_work(admin_client)
    part_title = admin_client.get(f'/api/works/{WORK_ID}').data['title']
    try:
        log = watch()
        assert admin_client.post('/api/works/omnibus', data={
            'omnibus': work_id,
            'works': [{'id': WORK_ID}]}).status_code == 200
        row = log.find('Teos', 'Päivitys', 'Kokoomateos', work_id)
        assert row['old_value'] == ''

        log = watch()
        assert admin_client.post('/api/works/omnibus', data={
            'omnibus': work_id,
            'works': [{'id': WORK_ID}]}).status_code == 200
        assert log.rows() == [], 'unchanged parts are not logged'

        log = watch()
        assert admin_client.post('/api/works/omnibus', data={
            'omnibus': work_id, 'works': []}).status_code == 200
        row = log.find('Teos', 'Päivitys', 'Kokoomateos', work_id)
        assert row['old_value'] == part_title
    finally:
        admin_client.post('/api/works/omnibus',
                          data={'omnibus': work_id, 'works': []})
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200


def test_work_links_old_value(admin_client, watch):
    work_id = _new_work(admin_client)
    try:
        assert admin_client.put('/api/works', data={'data': {
            'id': work_id, 'links': [
                {'link': 'https://a.example', 'description': 'A'},
                {'link': 'https://b.example', 'description': ''}]}}
        ).status_code == 200

        log = watch()
        assert admin_client.put('/api/works', data={'data': {
            'id': work_id, 'links': [
                {'link': 'https://c.example', 'description': 'C'}]}}
        ).status_code == 200
        row = log.find('Teos', 'Päivitys', 'Linkit', work_id)
        assert row['old_value'] == 'https://a.example (A), https://b.example'
    finally:
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200


def test_publisher_links_only_change_is_logged(admin_client, watch):
    try:
        response = admin_client.post('/api/publishers', data={'data': {
            'name': NAME, 'fullname': NAME + ' Oy', 'links': [
                {'link': 'https://old.example', 'description': 'Vanha'}]}})
        assert response.status_code == 201, response.data
        pub_id = _id(response)

        log = watch()
        assert admin_client.put('/api/publishers', data={'data': {
            'id': pub_id, 'name': NAME, 'fullname': NAME + ' Oy',
            'links': [{'link': 'https://new.example',
                       'description': 'Uusi'}]}}).status_code == 200
        row = log.find('Kustantaja', 'Päivitys', 'Linkit', pub_id)
        assert row['old_value'] == 'https://old.example (Vanha)'
    finally:
        session = new_session()
        try:
            session.query(PublisherLink).filter(
                PublisherLink.publisher_id.in_(
                    session.query(Publisher.id)
                    .filter(Publisher.name == NAME))
            ).delete(synchronize_session=False)
            session.commit()
        finally:
            session.close()
        _delete_by(Publisher, name=NAME)


def test_change_delete_leaves_trace(admin_client, watch, admin_id,
                                    caplog):
    work_id = _new_work(admin_client)
    try:
        log = watch()
        assert admin_client.put('/api/works', data={'data': {
            'id': work_id, 'misc': 'jäljitettävä'}}).status_code == 200
        session = new_session()
        try:
            change_id = session.execute(text(
                'SELECT id FROM suomisf.log WHERE id > :start'
                " AND table_id = :wid AND field_name = 'Muuta'"),
                {'start': log.start, 'wid': work_id}).scalar()
        finally:
            session.close()
        assert change_id

        with caplog.at_level('WARNING'):
            assert admin_client.delete(
                f'/api/changes/{change_id}').status_code == 200
        trace = [r.getMessage() for r in caplog.records
                 if 'Change log row deleted' in r.getMessage()]
        assert len(trace) == 1
        assert f'deleted by user {admin_id}: ' in trace[0]
        assert f'id={change_id} ' in trace[0]
        assert f'table_id={work_id} ' in trace[0]
        assert 'field=Muuta' in trace[0]

        assert admin_client.delete(
            f'/api/changes/{change_id}').status_code == 404
    finally:
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200


# ---------------------------------------------------------------------------
# Unchanged fields and the change history's derived new values
# ---------------------------------------------------------------------------

ENGLISH = 1  # language "englanti"


def _edition_of(admin_client, work_id):
    edition_id = admin_client.get(f'/api/works/{work_id}').data[
        'editions'][0]['id']
    return admin_client.get(f'/api/editions/{edition_id}').data


def test_unchanged_save_logs_nothing(admin_client, watch):
    """Saving an edition or a work's language unchanged writes no log
    rows. Kieli, Painosnro and Kustantajan sarja used to be logged on
    every save."""
    work_id = _new_work(admin_client)
    try:
        edition = _edition_of(admin_client, work_id)
        log = watch()
        assert admin_client.put('/api/editions', data={'data': edition}
                                ).status_code == 200
        assert [r['field_name'] for r in log.rows()] == []

        lang = {'id': work_id, 'language': {'id': ENGLISH}}
        assert admin_client.put('/api/works', data={'data': lang}
                                ).status_code == 200
        log = watch()
        assert admin_client.put('/api/works', data={'data': lang}
                                ).status_code == 200
        assert [r['field_name'] for r in log.rows()] == []
    finally:
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200


def _history(admin_client, work_id, field):
    rows = admin_client.get(f'/api/work/{work_id}/changes').data
    return [r for r in rows if r['field'] == field]


def test_history_derives_new_values(admin_client):
    """Each change's new value is the next change's old value; the newest
    one's is the current value."""
    work_id = _new_work(admin_client)
    try:
        initial = admin_client.get(f'/api/works/{work_id}').data['subtitle']
        for subtitle in ('Eka', 'Toka'):
            assert admin_client.put('/api/works', data={'data': {
                'id': work_id, 'subtitle': subtitle}}).status_code == 200
        rows = _history(admin_client, work_id, 'Alaotsikko')
        assert [(r['old_value'], r['new_value'], r['new_value_source'])
                for r in rows] == [('Eka', 'Toka', 'current'),
                                   (initial, 'Eka', 'next')]
        assert all(r['target'] == 'Teos' for r in rows)
    finally:
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200


def test_history_undoes_tag_events(admin_client, new_tags):
    """A single tag addition is an event, not an old list: the list
    change before it gets the list without that tag."""
    work_id = _new_work(admin_client)
    first = _create_tag(admin_client, f'{NAME} a')
    second = _create_tag(admin_client, f'{NAME} b')
    try:
        assert admin_client.put('/api/works', data={'data': {
            'id': work_id, 'tags': [{'id': first}]}}).status_code == 200
        assert admin_client.put(
            f'/api/work/{work_id}/tags/{second}').status_code == 200
        rows = _history(admin_client, work_id, 'Asiasanat')
        assert rows[0]['old_value'] == f'Lisätty: {NAME} b'
        assert rows[0]['new_value'] is None
        assert rows[1]['old_value'] == ''
        assert rows[1]['new_value'] == f'{NAME} a'
    finally:
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200


def test_history_aliases_and_edition_target(admin_client):
    """Old field names map to current ones and edition rows name the
    edition."""
    work_id = _new_work(admin_client)
    session = new_session()
    try:
        edition = _edition_of(admin_client, work_id)
        session.execute(text(
            "INSERT INTO suomisf.log (table_name, field_name, table_id,"
            " object_name, action, old_value, date) VALUES ('Painos',"
            " 'Sivumäärä', :id, 'x', 'Päivitys', '99', now())"),
            {'id': edition['id']})
        session.commit()
        rows = _history(admin_client, work_id, 'Sivuja')
        assert [(r['field_name'], r['old_value']) for r in rows] == [
            ('Sivumäärä', '99')]
        assert rows[0]['target'] == f"{edition['editionnum']}. painos (2099)"
    finally:
        session.execute(text(
            "DELETE FROM suomisf.log WHERE table_name = 'Painos'"
            " AND table_id = :id"), {'id': edition['id']})
        session.commit()
        session.close()
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200


def test_history_hides_editor_email(admin_client, api_client):
    """The public history names the editor but never their email."""
    work_id = _new_work(admin_client)
    try:
        assert admin_client.put('/api/works', data={'data': {
            'id': work_id, 'subtitle': 'Posti'}}).status_code == 200
        rows = api_client.get(f'/api/work/{work_id}/changes').data
        assert rows and all(set(r['user']) == {'id', 'name'}
                            for r in rows if r['user'])
    finally:
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200


# ---------------------------------------------------------------------------
# Saved lists and references: the log keeps what was there before
# ---------------------------------------------------------------------------

PERSON_NAME = 'Unsworth, Barry'  # PERSON_ID
TRANSLATOR = 2


def _translators(admin_client, edition_id):
    data = admin_client.get(f'/api/editions/{edition_id}').data
    return [c['person']['name'] for c in data['contributions']]


def _save_translators(admin_client, edition, people):
    response = admin_client.put('/api/editions', data={'data': {
        'id': edition['id'], 'editionnum': edition['editionnum'],
        'contributors': [{'person': p, 'role': {'id': TRANSLATOR},
                          'description': None} for p in people]}})
    assert response.status_code == 200, response.data


def test_edition_last_contributor_removed(admin_client, watch):
    """Removing an edition's only contributor, and nothing else, used to
    answer OK without saving."""
    work_id = _new_work(admin_client)
    try:
        edition = _edition_of(admin_client, work_id)
        _save_translators(admin_client, edition, [{'id': PERSON_ID}])
        log = watch()
        _save_translators(admin_client, edition, [])
        assert _translators(admin_client, edition['id']) == []
        row = log.find('Painos', 'Päivitys', 'Tekijät', edition['id'])
        assert row['old_value'] == f'{PERSON_NAME} [Kääntäjä]'

        log = watch()
        _save_translators(admin_client, edition, [])
        assert log.rows() == []
    finally:
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200


def test_edition_new_person_logs_old_contributors(admin_client, watch):
    """With a person typed as a new name the log used to get the new list
    as the old value."""
    new_person = NAME + ' Kääntäjä'
    work_id = _new_work(admin_client)
    try:
        edition = _edition_of(admin_client, work_id)
        _save_translators(admin_client, edition, [{'id': PERSON_ID}])
        log = watch()
        _save_translators(admin_client, edition, [new_person])
        assert _translators(admin_client, edition['id']) == [new_person]
        row = log.find('Painos', 'Päivitys', 'Tekijät', edition['id'])
        assert row['old_value'] == f'{PERSON_NAME} [Kääntäjä]'
    finally:
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200
        _delete_by(Person, name=new_person)


def test_bookseries_parent(admin_client, watch):
    """The parent series is logged and can be removed; both used to be
    ignored. A typed name must be a series that exists."""
    parent_name, unknown = NAME + ' yläsarja', NAME + ' sidos'

    def parent():
        data = admin_client.get(f'/api/bookseries/{series_id}').data
        return data['partof'] and data['partof']['name']

    def save(value):
        return admin_client.put('/api/bookseries', data={'data': {
            'id': series_id, 'partof': value}})

    try:
        response = admin_client.post('/api/bookseries', data={'data': {
            'name': parent_name}})
        parent_id = _id(response)
        response = admin_client.post('/api/bookseries', data={'data': {
            'name': NAME, 'partof': parent_name}})
        assert response.status_code == 201, response.data
        series_id = _id(response)
        assert parent() == parent_name

        for empty in (None, ''):
            log = watch()
            assert save(empty).status_code == 200
            assert parent() is None
            row = log.find('Kirjasarja', 'Päivitys', 'Kuuluu sarjaan',
                           series_id)
            assert row['old_value'] == parent_name
            log = watch()
            assert save({'id': parent_id}).status_code == 200
            assert parent() == parent_name
            row = log.find('Kirjasarja', 'Päivitys', 'Kuuluu sarjaan',
                           series_id)
            assert row['old_value'] == ''

        log = watch()
        assert save({'id': parent_id}).status_code == 200
        # "id" inside the typed name used to be taken for an object's id
        for bad in (unknown, {'id': 999999999}, {'id': 'abc'}):
            assert save(bad).status_code == 400, bad
        assert parent() == parent_name
        assert log.rows() == []

        response = admin_client.post('/api/bookseries', data={'data': {
            'name': unknown, 'partof': unknown + ' 2'}})
        assert response.status_code == 400
    finally:
        _delete_by(Bookseries, name=NAME)
        _delete_by(Bookseries, name=parent_name)
        assert _count_by(Bookseries, name=unknown) == 0


def test_dust_jacket_labels(admin_client, watch):
    """Kansipaperi is logged and shown as saved: 2 is no, 3 is yes. The
    two were swapped."""
    work_id = _new_work(admin_client)
    try:
        edition = _edition_of(admin_client, work_id)
        for value, old in ((3, 'Ei tietoa'), (2, 'Kyllä'), (1, 'Ei')):
            log = watch()
            assert admin_client.put('/api/editions', data={'data': {
                'id': edition['id'], 'editionnum': edition['editionnum'],
                'dustcover': value}}).status_code == 200
            row = log.find('Painos', 'Päivitys', 'Kansipaperi',
                           edition['id'])
            assert row['old_value'] == old
        rows = _history(admin_client, work_id, 'Kansipaperi')
        assert [(r['old_value'], r['new_value']) for r in rows] == [
            ('Ei', 'Ei tietoa'), ('Kyllä', 'Ei'), ('Ei tietoa', 'Kyllä')]
    finally:
        assert admin_client.delete(f'/api/works/{work_id}').status_code == 200


def test_migration_068_swaps_dust_jacket_rows_once(app):
    """Rows written between the code change that swapped the labels
    (2024-04-28) and its fix are corrected; the older ones were right.
    Running it again changes nothing."""
    path = os.path.join(os.path.dirname(__file__), '..', '..', 'migrations',
                        '068_dust_jacket_log_labels.sql')
    with open(path, encoding='utf-8') as file:
        migration = file.read()
    rows = [('Kansipaperi', '2024-01-07', 'Kyllä', 'Kyllä'),
            ('Kansipaperi', '2024-10-12', 'Kyllä', 'Ei'),
            ('Kansipaperi', '2026-02-01', 'Ei', 'Kyllä'),
            ('Kansipaperi', '2026-02-01', 'Ei tietoa', 'Ei tietoa'),
            ('Ylivetokansi', '2026-02-01', 'Kyllä', 'Kyllä')]
    session = new_session()
    try:
        for field, date, old, _ in rows:
            session.execute(text(
                "INSERT INTO suomisf.log (table_name, field_name, table_id,"
                " object_name, action, old_value, date) VALUES ('Painos',"
                " :field, -68, 'x', 'Päivitys', :old, :date)"),
                {'field': field, 'old': old, 'date': date})
        for _ in range(2):
            session.connection().exec_driver_sql(migration)
            assert session.execute(text(
                'SELECT old_value FROM suomisf.log WHERE table_id = -68'
                ' ORDER BY id')).scalars().all() == [r[3] for r in rows]
    finally:
        session.rollback()
        session.close()


def test_person_nationality_logged_only_when_changed(admin_client, watch):
    """Kansallisuus used to be logged on every save of a person who has
    one, and removing it with null answered 500."""
    def save(value):
        response = admin_client.put('/api/people', data={'data': {
            'id': person_id, 'nationality': value}})
        assert response.status_code == 200, response.data
        return admin_client.get(f'/api/people/{person_id}').data[
            'nationality']

    british = admin_client.get(f'/api/people/{PERSON_ID}').data['nationality']
    try:
        person_id = _id(admin_client.post('/api/people', data={'data': {
            'name': NAME, 'nationality': british}}))
        log = watch()
        # as picked, and as typed without picking it from the list
        for same in (british, {'id': british['id']}, british['name']):
            assert save(same)['id'] == british['id']
        assert log.rows() == []

        for empty in (None, ''):
            log = watch()
            assert save(empty) is None
            row = log.find('Henkilö', 'Päivitys', 'Kansallisuus', person_id)
            assert row['old_value'] == british['name']
            log = watch()
            assert save(empty) is None
            assert log.rows() == []
            assert save(british)['id'] == british['id']
            row = log.find('Henkilö', 'Päivitys', 'Kansallisuus', person_id)
            assert row['old_value'] == ''
    finally:
        _delete_by(Person, name=NAME)


def test_story_genres_and_tags_logged_by_name(admin_client, watch, new_tags,
                                              story_id):
    """As for a work: the names that were there. It used to log the ids of
    the change run together ("113")."""
    tag_ids = [_create_tag(admin_client, name) for name in new_tags]
    genres = {g['id']: g['name'] for g in admin_client.get('/api/genres').data}
    first, second, third = sorted(genres)[:3]

    def save(**fields):
        response = admin_client.put('/api/shorts', data={'data': {
            'id': story_id, **fields}})
        assert response.status_code == 200, response.data

    log = watch()
    save(genres=[{'id': first}, {'id': second}],
         tags=[{'id': i} for i in tag_ids])
    for field in ('Genret', 'Asiasanat'):
        assert log.find('Novelli', 'Päivitys', field,
                        story_id)['old_value'] == ''
    log = watch()
    save(genres=[{'id': third}], tags=[{'id': tag_ids[1]}])
    assert log.find('Novelli', 'Päivitys', 'Genret', story_id)[
        'old_value'] == ','.join(sorted([genres[first], genres[second]]))
    assert log.find('Novelli', 'Päivitys', 'Asiasanat', story_id)[
        'old_value'] == ','.join(new_tags)
    log = watch()
    save(genres=[{'id': third}], tags=[{'id': tag_ids[1]}])
    assert log.rows() == []


def test_issue_log_names_and_unchanged_save(admin_client, watch):
    """The issue's fields are logged by the form's Finnish names, and the
    empty texts the form sends for missing ones are no change."""
    response = admin_client.post('/api/issues', data={
        'magazine_id': MAGAZINE_ID, 'number': 1, 'year': 2099})
    assert response.status_code == 201, response.data
    issue_id = _id(response)
    try:
        log = watch()
        empty = dict.fromkeys(('number_extra', 'cover_number', 'notes',
                               'title', 'link', 'image_attr', 'image_src'),
                              '')
        response = admin_client.put('/api/issues', data={
            'id': issue_id, 'number': 1, 'year': 2099, 'count': None,
            'pages': None, 'size': None, **empty})
        assert response.status_code == 200, response.data
        assert log.rows() == []

        size = admin_client.get('/api/issues/sizes').data[0]
        assert admin_client.put('/api/issues', data={
            'id': issue_id, 'number': 2, 'number_extra': 'B',
            'cover_number': '2/2099', 'count': 3, 'year': 2098,
            'pages': 40, 'size': size, 'link': 'https://example.invalid',
            'notes': 'a', 'title': 'b', 'image_attr': 'c',
            'image_src': 'd'}).status_code == 200
        assert {(r['field_name'], r['old_value']) for r in log.rows()} == {
            ('Numero', '1'), ('Numeron tarkenne', None),
            ('Numero kannessa', None), ('Juokseva numero', None),
            ('Vuosi', '2099'), ('Sivuja', None), ('Koko', ''),
            ('Linkki', None), ('Kommentit', None), ('Otsikko', None),
            ('Kuvan lähde', None), ('Kuva', None)}
    finally:
        admin_client.delete(f'/api/issues/{issue_id}')
