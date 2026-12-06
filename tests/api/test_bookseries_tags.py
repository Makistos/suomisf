"""
SuomiSF API: tags on book series.

A series carries tags like a work or story. Each test makes its own series
and tags through the API and removes them afterwards.
"""
import pytest
from sqlalchemy import text

from app.route_helpers import new_session

from .test_works import TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD

PREFIX = 'Sarjatagitesti'


def _sql(sql, **params):
    session = new_session()
    try:
        rows = session.execute(text(sql), params)
        result = rows.all() if rows.returns_rows else None
        session.commit()
        return result
    finally:
        session.close()


def _cleanup():
    pattern = PREFIX + '%'
    _sql('DELETE FROM suomisf.bookseriestag WHERE bookseries_id IN '
         '(SELECT id FROM suomisf.bookseries WHERE name LIKE :p)',
         p=pattern)
    _sql('DELETE FROM suomisf.tag_import_replace WHERE tag_id IN '
         '(SELECT id FROM suomisf.tag WHERE name LIKE :p)', p=pattern)
    _sql('DELETE FROM suomisf.bookseriestag WHERE tag_id IN '
         '(SELECT id FROM suomisf.tag WHERE name LIKE :p)', p=pattern)
    _sql("DELETE FROM suomisf.log WHERE table_name = 'Kirjasarja' "
         'AND object_name LIKE :p', p=pattern)
    _sql('DELETE FROM suomisf.bookseries WHERE name LIKE :p', p=pattern)
    _sql('DELETE FROM suomisf.tag WHERE name LIKE :p', p=pattern)


@pytest.fixture
def admin_client(api_client):
    api_client.login(TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD)
    return api_client


@pytest.fixture
def world(admin_client):
    """Two series and three tags, none attached yet."""
    _cleanup()
    ids = {}
    for key in ('s1', 's2'):
        response = admin_client.post('/api/bookseries', data={'data': {
            'name': f'{PREFIX} {key}'}})
        assert response.status_code == 201, response.data
        ids[key] = int(response.data)
    for key in ('a', 'b', 'c'):
        response = admin_client.post('/api/tags', data={'data': {
            'name': f'{PREFIX} {key}'}})
        assert response.status_code == 201, response.data
        ids[key] = int(response.data['id'])
    yield ids
    _cleanup()


def _put_tags(client, series_id, tags):
    response = client.put('/api/bookseries', data={'data': {
        'id': series_id, 'tags': tags}})
    assert response.status_code == 200, response.data


def _series_tag_ids(client, series_id):
    response = client.get(f'/api/bookseries/{series_id}')
    assert response.status_code == 200
    return sorted(t['id'] for t in response.data['tags'])


def test_save_series_tags_and_read_back(admin_client, world):
    _put_tags(admin_client, world['s1'],
              [{'id': world['a']}, {'id': world['b']}])
    assert _series_tag_ids(admin_client, world['s1']) == \
        sorted([world['a'], world['b']])
    tag = admin_client.get(f'/api/bookseries/{world["s1"]}').data['tags'][0]
    assert set(tag) >= {'id', 'name', 'type'}
    # Saving a shorter list removes the rest.
    _put_tags(admin_client, world['s1'], [{'id': world['b']}])
    assert _series_tag_ids(admin_client, world['s1']) == [world['b']]


def test_save_series_creates_new_tag_by_name(admin_client, world):
    name = f'{PREFIX} uusi'
    _put_tags(admin_client, world['s1'], [{'id': 0, 'name': name},
                                           {'name': name}])
    tags = admin_client.get(f'/api/bookseries/{world["s1"]}').data['tags']
    assert [t['name'] for t in tags] == [name]


def test_create_series_with_tags(admin_client, world):
    response = admin_client.post('/api/bookseries', data={'data': {
        'name': f'{PREFIX} luotu', 'tags': [{'id': world['a']}]}})
    assert response.status_code == 201, response.data
    assert _series_tag_ids(admin_client, int(response.data)) == [world['a']]


def _series_log(series_id):
    return _sql(
        "SELECT field_name, old_value FROM suomisf.log "
        "WHERE table_name = 'Kirjasarja' AND table_id = :i "
        "ORDER BY id", i=series_id)


def test_series_tag_change_logged(admin_client, world):
    _put_tags(admin_client, world['s1'], [{'id': world['a']}])
    _put_tags(admin_client, world['s1'], [{'id': world['b']}])
    rows = [r for r in _series_log(world['s1']) if r[0] == 'Asiasanat']
    assert [r[1] for r in rows] == ['', f'{PREFIX} a']
    # An unchanged list writes nothing.
    _put_tags(admin_client, world['s1'], [{'id': world['b']}])
    assert len([r for r in _series_log(world['s1'])
                if r[0] == 'Asiasanat']) == 2


def test_tag_info_lists_series(admin_client, world):
    _put_tags(admin_client, world['s2'], [{'id': world['a']}])
    _put_tags(admin_client, world['s1'], [{'id': world['a']}])
    response = admin_client.get(f'/api/tags/{world["a"]}')
    assert response.status_code == 200
    assert response.data['bookseries'] == [
        {'id': world['s1'], 'name': f'{PREFIX} s1'},
        {'id': world['s2'], 'name': f'{PREFIX} s2'}]
    assert admin_client.get(
        f'/api/tags/{world["b"]}').data['bookseries'] == []


def test_tag_count_includes_series(admin_client, world):
    _put_tags(admin_client, world['s1'], [{'id': world['a']}])
    rows = {t['id']: t for t in admin_client.get('/api/tagsquick').data}
    assert rows[world['a']]['seriescount'] == 1
    assert rows[world['b']]['seriescount'] == 0


def test_merge_moves_series_tags(admin_client, world):
    _put_tags(admin_client, world['s1'],
              [{'id': world['a']}, {'id': world['b']}])
    _put_tags(admin_client, world['s2'], [{'id': world['a']}])
    # The first id is the tag kept, the second is merged into it.
    response = admin_client.post(
        f'/api/tags/{world["b"]}/merge/{world["a"]}')
    assert response.status_code == 200, response.data
    assert _series_tag_ids(admin_client, world['s1']) == [world['b']]
    assert _series_tag_ids(admin_client, world['s2']) == [world['b']]
    assert _sql('SELECT count(*) FROM suomisf.bookseriestag '
                'WHERE tag_id = :t', t=world['b'])[0][0] == 2


def test_delete_refused_when_series_use_tag(admin_client, world):
    _put_tags(admin_client, world['s1'], [{'id': world['c']}])
    response = admin_client.delete(f'/api/tags/{world["c"]}')
    assert response.status_code == 400
    assert 'Asiasanaa käytetään kirjasarjojen kanssa.' in str(response.data)
    _put_tags(admin_client, world['s1'], [])
    assert admin_client.delete(
        f'/api/tags/{world["c"]}').status_code == 200


def test_delete_series_removes_its_tags(admin_client, world):
    _put_tags(admin_client, world['s1'], [{'id': world['a']}])
    assert admin_client.delete(
        f'/api/bookseries/{world["s1"]}').status_code == 200
    assert admin_client.get(
        f'/api/tags/{world["a"]}').data['bookseries'] == []


def test_put_delete_series_tag_route(admin_client, world):
    path = f'/api/bookseries/{world["s1"]}/tags/{world["a"]}'
    assert admin_client.put(path).status_code == 200
    assert _series_tag_ids(admin_client, world['s1']) == [world['a']]
    # Adding twice is harmless.
    assert admin_client.put(path).status_code == 200
    assert _series_tag_ids(admin_client, world['s1']) == [world['a']]
    rows = [r for r in _series_log(world['s1']) if r[0] == 'Asiasanat']
    assert [r[1] for r in rows] == [f'Lisätty: {PREFIX} a']
    assert admin_client.delete(path).status_code == 200
    assert _series_tag_ids(admin_client, world['s1']) == []
    assert admin_client.delete(path).status_code == 400
    rows = [r for r in _series_log(world['s1']) if r[0] == 'Asiasanat']
    assert [r[1] for r in rows][-1] == f'Poistettu: {PREFIX} a'


def test_series_tag_route_errors(admin_client, world):
    assert admin_client.put(
        f'/api/bookseries/x/tags/{world["a"]}').status_code == 400
    assert admin_client.put(
        f'/api/bookseries/999999/tags/{world["a"]}').status_code == 404
    assert admin_client.put(
        f'/api/bookseries/{world["s1"]}/tags/999999').status_code == 404


def test_series_tag_route_requires_admin(api_client):
    assert api_client.put('/api/bookseries/1/tags/1').status_code in (
        401, 403)
    assert api_client.delete('/api/bookseries/1/tags/1').status_code in (
        401, 403)


@pytest.mark.parametrize('tags', ['x', {'id': 1}, [1], [None]])
def test_save_series_rejects_malformed_tags(admin_client, world, tags):
    response = admin_client.put('/api/bookseries', data={'data': {
        'id': world['s1'], 'tags': tags}})
    assert response.status_code == 400, response.data
    assert 'Virheelliset asiasanat' in str(response.data)


@pytest.mark.parametrize('tag_id', [999999, 'abc'])
def test_save_series_rejects_unknown_tag_id(admin_client, world, tag_id):
    response = admin_client.put('/api/bookseries', data={'data': {
        'id': world['s1'], 'tags': [{'id': tag_id}]}})
    assert response.status_code == 400, response.data
    assert 'Asiasanaa ei löydy' in str(response.data)
    assert _series_tag_ids(admin_client, world['s1']) == []
