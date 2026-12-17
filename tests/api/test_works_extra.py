"""
SuomiSF API Work Extra Tests

Tests for work-related endpoints not covered by other test files.
Includes omnibus, work types, work tags, random incomplete, and shorts save.

Note: Run tests/scripts/setup_test_db.py before running these tests.
"""

import pytest
from sqlalchemy import text

from app.impl_works import KIRJASAMPO_MISSING_TAG_ID, OMNIBUS_TYPE
from app.route_helpers import new_session

from .base_test import BaseAPITest
from .test_works import TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD


# -------------------------------------------------------------------
# Shared fixtures
# -------------------------------------------------------------------

@pytest.fixture
def admin_client(api_client):
    """Get an API client logged in as admin."""
    api_client.login(TEST_ADMIN_NAME, TEST_ADMIN_PASSWORD)
    return api_client


# -------------------------------------------------------------------
# Test data
# -------------------------------------------------------------------

# Work 1 is a basic novel (type 1 = Romaani)
BASIC_WORK_ID = 1

# Work 27 is "Yön ja päivän tarinoita", a collection with shorts
COLLECTION_WORK_ID = 27

# Work type 1 = Romaani (novel)
WORK_TYPE_NOVEL = 1

# Work type 2 = Kokoelma (collection)
WORK_TYPE_COLLECTION = 2

# Tag 1 for tag tests
TAG_ID = 1


# -------------------------------------------------------------------
# Test classes
# -------------------------------------------------------------------

class TestWorksByType(BaseAPITest):
    """Tests for GET /api/works/bytype/{worktype} endpoint."""

    def test_works_bytype_has_fields(self, api_client):
        """GET /api/works/bytype/1 (novels) should return 200.

        Also checks:
        - GET /api/works/bytype/{type} should return a list.
        - Works returned by type should have required fields.
        """
        response = api_client.get(f'/api/works/bytype/{WORK_TYPE_NOVEL}')
        response.assert_success()

        data = response.data
        if data is not None:
            assert isinstance(data, list), "Response should be a list"

        if data and len(data) > 0:
            work = data[0]
            assert 'id' in work, "Work missing 'id'"
            assert 'title' in work, "Work missing 'title'"

    def test_works_bytype_collection(self, api_client):
        """GET /api/works/bytype/2 (collections) returns collections."""
        response = api_client.get(f'/api/works/bytype/{WORK_TYPE_COLLECTION}')
        response.assert_success()

        data = response.data
        if data is not None:
            assert isinstance(data, list)

    def test_works_bytype_invalid_type(self, api_client):
        """GET /api/works/bytype/{invalid} returns 400."""
        response = api_client.get('/api/works/bytype/invalid')
        assert response.status_code == 400

    def test_works_bytype_nonexistent_type(self, api_client):
        """GET /api/works/bytype/{nonexistent} returns data or error."""
        response = api_client.get('/api/works/bytype/999')
        assert response.status_code == 200


class TestWorkOmnibus(BaseAPITest):
    """Tests for omnibus endpoints."""

    def test_get_omnibus_returns_data(self, api_client):
        """GET /api/works/{id}/omnibus should return 200.

        Also checks:
        - GET /api/works/{id}/omnibus returns data structure.
        """
        response = api_client.get(f'/api/works/{BASIC_WORK_ID}/omnibus')
        response.assert_success()

        # May return list or None for work without omnibus entries
        data = response.data
        if data is not None:
            assert isinstance(data, (list, dict))

    def test_get_omnibus_nonexistent_work(self, api_client):
        """GET /api/works/{id}/omnibus for nonexistent work."""
        response = api_client.get('/api/works/999999999/omnibus')
        assert response.status_code == 200

    def test_create_omnibus_self_reference_is_400(self, admin_client):
        """A work can't be its own omnibus."""
        response = admin_client.post('/api/works/omnibus', data={
            'omnibus_id': BASIC_WORK_ID,
            'work_id': BASIC_WORK_ID,
            'explanation': 'Test omnibus entry'
        })
        assert response.status_code == 400

    def test_create_omnibus_missing_fields(self, admin_client):
        """POST /api/works/omnibus with missing fields returns error."""
        response = admin_client.post('/api/works/omnibus', data={})
        assert response.status_code == 400


class TestWorkTags(BaseAPITest):
    """Tests for work tag endpoints."""

    def test_add_tag_invalid_work_id(self, admin_client):
        """PUT /api/work/{invalid}/tags/{tagid} returns 400."""
        response = admin_client.put(f'/api/work/invalid/tags/{TAG_ID}')
        assert response.status_code == 400

    def test_add_tag_invalid_tag_id(self, admin_client):
        """PUT /api/work/{id}/tags/{invalid} returns 400."""
        response = admin_client.put(f'/api/work/{BASIC_WORK_ID}/tags/invalid')
        assert response.status_code == 400

    def test_remove_tag_invalid_ids(self, admin_client):
        """DELETE /api/work/{invalid}/tags/{invalid} returns 400."""
        response = admin_client.delete('/api/work/invalid/tags/invalid')
        assert response.status_code == 400

    def test_add_tag_nonexistent_work(self, admin_client):
        """PUT /api/work/{nonexistent}/tags/{tagid} handles gracefully."""
        response = admin_client.put(f'/api/work/999999999/tags/{TAG_ID}')
        assert response.status_code == 404

    def test_add_tag_nonexistent_tag(self, admin_client):
        """PUT /api/work/{id}/tags/{nonexistent} handles gracefully."""
        url = f'/api/work/{BASIC_WORK_ID}/tags/999999999'
        response = admin_client.put(url)
        assert response.status_code == 404


class TestRandomIncompleteWorks(BaseAPITest):
    """Tests for POST /api/works/random/incomplete endpoint.

    Note: This endpoint has a database bug (DISTINCT + ORDER BY RANDOM())
    that causes 500 errors. Tests document this behavior.
    """

    def test_random_incomplete_processes_request(self, api_client):
        """POST /api/works/random/incomplete processes request."""
        response = api_client.post('/api/works/random/incomplete', data={})
        assert response.status_code == 200

    def test_random_incomplete_with_count(self, api_client):
        """POST /api/works/random/incomplete with count parameter."""
        response = api_client.post('/api/works/random/incomplete', data={
            'count': 5
        })
        assert response.status_code == 200

        if response.status_code == 200:
            data = response.data
            if data is not None:
                # Endpoint returns {"works": [...], "total": N}
                assert isinstance(data, dict)
                assert isinstance(data.get('works'), list)

    def test_random_incomplete_with_edition_fields(self, api_client):
        """Edition-level fields filter on the edition subquery.

        page_count/size/binding used to reference a nonexistent alias and
        returned 500.
        """
        for field in ('page_count', 'size', 'binding'):
            response = api_client.post('/api/works/random/incomplete', data={
                'count': 5,
                'missing_fields': [field]
            })
            assert response.status_code == 200, field
            assert response.data['works'], field

    def test_random_incomplete_binding_counts_unknown(self, api_client):
        """An edition whose binding is "Ei tietoa/muu" (id 1) has no
        binding: unknown is stored as that type, not as NULL."""
        session = new_session()
        try:
            unknown = session.execute(text(
                'SELECT count(DISTINCT work_id) FROM suomisf.edition'
                ' WHERE binding_id IS NULL OR binding_id IN (0, 1)')).scalar()
        finally:
            session.close()
        assert unknown > 0
        response = api_client.post('/api/works/random/incomplete', data={
            'count': 1, 'missing_fields': ['binding']})
        assert response.status_code == 200
        assert response.data['total'] == unknown

    def test_random_incomplete_adaptation_link(self, api_client):
        """adaptation_link (Sovitukset admin tool): works tagged elokuva or
        tv-sarja without a TMDb, IMDb or Wikidata link; one given an IMDb
        link leaves the list."""
        tagged_without = """
            SELECT {what} FROM suomisf.work w
            WHERE EXISTS (SELECT 1 FROM suomisf.worktag t
                          WHERE t.work_id = w.id AND t.tag_id IN (401, 424))
            AND NOT EXISTS (SELECT 1 FROM suomisf.worklink l WHERE l.work_id = w.id
                AND (l.link ILIKE '%themoviedb.org/%' OR l.link ILIKE '%imdb.com/%'
                     OR l.link ILIKE '%wikidata.org/%'))
            AND NOT EXISTS (
                WITH RECURSIVE chain(id) AS (
                    SELECT w.bookseries_id WHERE w.bookseries_id IS NOT NULL
                    UNION SELECT s.parent_id FROM suomisf.bookseries s
                          JOIN chain c ON s.id = c.id WHERE s.parent_id IS NOT NULL)
                SELECT 1 FROM chain JOIN suomisf.bookserieslink l ON l.bookseries_id = chain.id
                WHERE l.link ILIKE '%themoviedb.org/%' OR l.link ILIKE '%imdb.com/%'
                      OR l.link ILIKE '%wikidata.org/%')"""
        session = new_session()
        work = None
        try:
            expected = session.execute(text(tagged_without.format(what='count(*)'))).scalar()
            assert expected > 0
            response = api_client.post('/api/works/random/incomplete', data={
                'count': 100, 'missing_fields': ['adaptation_link']})
            assert response.status_code == 200
            assert response.data['total'] == expected
            works = response.data['works']
            assert works and all(
                any(t['id'] in (401, 424) for t in w['tags']) for w in works)
            # an IMDb link takes a work off the list
            work = session.execute(text(
                tagged_without.format(what='w.id') + ' ORDER BY w.id LIMIT 1')).scalar()
            session.execute(text(
                "INSERT INTO suomisf.worklink (work_id, link, description) "
                "VALUES (:w, 'https://www.imdb.com/title/tt0000001/', 'qq_imdb')"), {'w': work})
            session.commit()
            response = api_client.post('/api/works/random/incomplete', data={
                'count': 100, 'missing_fields': ['adaptation_link']})
            assert response.data['total'] == expected - 1
        finally:
            session.rollback()
            if work is not None:
                session.execute(text(
                    "DELETE FROM suomisf.worklink WHERE work_id = :w AND description = 'qq_imdb'"),
                    {'w': work})
                session.commit()
            session.close()

    def test_random_incomplete_adaptation_link_stored_wikipedia(self, api_client):
        """adaptation_link: a Wikipedia article stored as a film takes the
        work off the list; an article with no stored row (the book's own)
        does not."""
        session = new_session()
        work = None
        film = 'https://fi.wikipedia.org/wiki/Qq_elokuva'
        book = 'https://fi.wikipedia.org/wiki/Qq_romaani'

        def total():
            return api_client.post('/api/works/random/incomplete', data={
                'count': 100, 'missing_fields': ['adaptation_link']}).data['total']
        try:
            before = total()
            work = session.execute(text("""
                SELECT w.id FROM suomisf.work w
                WHERE EXISTS (SELECT 1 FROM suomisf.worktag t
                              WHERE t.work_id = w.id AND t.tag_id IN (401, 424))
                AND NOT EXISTS (SELECT 1 FROM suomisf.worklink l WHERE l.work_id = w.id
                    AND (l.link ILIKE '%themoviedb.org/%' OR l.link ILIKE '%imdb.com/%'
                         OR l.link ILIKE '%wikidata.org/%'))
                ORDER BY w.id LIMIT 1""")).scalar()
            session.execute(text(
                "INSERT INTO suomisf.worklink (work_id, link, description) "
                "VALUES (:w, :l, 'qq_wp')"), {'w': work, 'l': book})
            session.commit()
            assert total() == before
            session.execute(text(
                "INSERT INTO suomisf.worklink (work_id, link, description) "
                "VALUES (:w, :l, 'qq_wp')"), {'w': work, 'l': film})
            session.execute(text(
                "INSERT INTO suomisf.adaptation (source, source_id, kind, orig_title) "
                "VALUES ('wikipedia', 'fi:Qq_elokuva', 'film', 'Qq')"))
            session.commit()
            assert total() == before - 1
        finally:
            session.rollback()
            session.execute(text(
                "DELETE FROM suomisf.adaptation WHERE source_id = 'fi:Qq_elokuva'"))
            if work is not None:
                session.execute(text(
                    "DELETE FROM suomisf.worklink WHERE work_id = :w AND description = 'qq_wp'"),
                    {'w': work})
            session.commit()
            session.close()


    def test_random_incomplete_adaptation_link_series_has_one(self, api_client):
        """adaptation_link: a work whose book series, or a series above it,
        has an adaptation link is off the list: the series' adaptation
        shows on the work's page (owner, 2026-12-08)."""
        session = new_session()
        made = {}

        def total():
            return api_client.post('/api/works/random/incomplete', data={
                'count': 100, 'missing_fields': ['adaptation_link']}).data['total']
        try:
            work, old_series = session.execute(text("""
                SELECT w.id, w.bookseries_id FROM suomisf.work w
                WHERE w.bookseries_id IS NULL
                AND EXISTS (SELECT 1 FROM suomisf.worktag t
                            WHERE t.work_id = w.id AND t.tag_id IN (401, 424))
                AND NOT EXISTS (SELECT 1 FROM suomisf.worklink l WHERE l.work_id = w.id
                    AND (l.link ILIKE '%themoviedb.org/%' OR l.link ILIKE '%imdb.com/%'
                         OR l.link ILIKE '%wikidata.org/%'))
                ORDER BY w.id LIMIT 1""")).one()
            made['work'] = work
            parent = session.execute(text(
                "INSERT INTO suomisf.bookseries (name) VALUES ('qq ylasarja') RETURNING id")).scalar()
            child = session.execute(text(
                "INSERT INTO suomisf.bookseries (name, parent_id) VALUES ('qq alasarja', :p) RETURNING id"),
                {'p': parent}).scalar()
            made['series'] = [child, parent]
            session.execute(text("UPDATE suomisf.work SET bookseries_id = :s WHERE id = :w"),
                            {'s': child, 'w': work})
            session.commit()
            before = total()
            # a link that is no adaptation keeps it on the list
            session.execute(text(
                "INSERT INTO suomisf.bookserieslink (bookseries_id, link, description) "
                "VALUES (:s, 'https://example.com/qq', 'qq')"), {'s': parent})
            session.commit()
            assert total() == before
            session.execute(text(
                "INSERT INTO suomisf.bookserieslink (bookseries_id, link, description) "
                "VALUES (:s, 'https://www.themoviedb.org/tv/1', 'qq')"), {'s': parent})
            session.commit()
            assert total() == before - 1
        finally:
            session.rollback()
            if made.get('series'):
                session.execute(text("UPDATE suomisf.work SET bookseries_id = NULL WHERE id = :w"),
                                {'w': made['work']})
                session.execute(text("DELETE FROM suomisf.bookserieslink WHERE description = 'qq'"))
                for sid in made['series']:
                    session.execute(text("DELETE FROM suomisf.bookseries WHERE id = :s"), {'s': sid})
                session.commit()
            session.close()
    def test_hundred_works_do_not_run_out_of_connections(self, api_client):
        """ count=100 (the most) loads 100 works one by one; each kept its
        own connection until the request ended, so the database ran out of
        them (max_connections 100) and works went missing. """
        response = api_client.post(
            '/api/works/random/incomplete',
            data={'count': 100, 'missing_fields': ['kirjasampo_link']})
        assert response.status_code == 200
        assert response.data['total'] > 100
        assert len(response.data['works']) == 100

    def test_kirjasampo_searches_leave_out_kokoomateos(self, api_client):
        """ Neither Kirjasampo search lists a Kokoomateos: it shows its
        parts' tags. Work 6876 (Kokoomateos, no Kirjasampo link) gets a
        link for the "Asiasanat tuomatta" case, inside a rollback. """
        def listed(field):
            """ (ids of 10 random ones, total); 10 as the admin page asks,
            each work opens its own connection until the request ends """
            response = api_client.post('/api/works/random/incomplete',
                                       data={'count': 10,
                                             'missing_fields': [field]})
            assert response.status_code == 200
            return ({w['id'] for w in response.data['works']},
                    response.data['total'])

        assert OMNIBUS_TYPE == 6
        session = new_session()
        imported = session.execute(text(
            'SELECT kirjasampo_imported FROM suomisf.work WHERE id = 6876'
        )).scalar()
        try:
            omnibuses = {wid for (wid,) in session.execute(text(
                'SELECT id FROM suomisf.work WHERE type = 6'))}
            assert 6876 in omnibuses
            assert not listed('kirjasampo_link')[0] & omnibuses
            tags_total = listed('kirjasampo_tags')[1]
            session.execute(text(
                "INSERT INTO suomisf.worklink (work_id, link) VALUES "
                "(6876, 'https://www.kirjasampo.fi/fi/kulsa/qq')"))
            session.execute(text(
                'UPDATE suomisf.work SET kirjasampo_imported = NULL '
                'WHERE id = 6876'))
            session.commit()
            # now linked and never imported, it is still not counted
            ids, total = listed('kirjasampo_tags')
            assert total == tags_total
            assert 6876 not in ids
        finally:
            session.rollback()
            session.execute(text(
                "DELETE FROM suomisf.worklink WHERE work_id = 6876 "
                "AND link = 'https://www.kirjasampo.fi/fi/kulsa/qq'"))
            session.execute(text(
                'UPDATE suomisf.work SET kirjasampo_imported = :d '
                'WHERE id = 6876'), {'d': imported})
            session.commit()
            session.close()

    def test_random_incomplete_kirjasampo_link(self, api_client):
        """kirjasampo_link: works without a Kirjasampo link, leaving out
        those tagged as missing from Kirjasampo (tag id, not name)."""
        tag = KIRJASAMPO_MISSING_TAG_ID
        no_link = """
            SELECT count(*) FROM suomisf.work w WHERE w.type <> 6
                AND NOT EXISTS (
                SELECT 1 FROM suomisf.worklink l WHERE l.work_id = w.id
                AND l.link LIKE '%kirjasampo.fi%')"""
        session = new_session()
        try:
            work = session.execute(text(
                no_link.replace('count(*)', 'w.id') + """
                AND NOT EXISTS (SELECT 1 FROM suomisf.worktag t
                    WHERE t.work_id = w.id AND t.tag_id = :t)
                ORDER BY w.id LIMIT 1"""), {'t': tag}).scalar()
            assert work is not None
            if session.execute(text(
                    'SELECT 1 FROM suomisf.tag WHERE id = :t'),
                    {'t': tag}).scalar() is None:
                session.execute(text(
                    'INSERT INTO suomisf.tag (id, name) VALUES (:t, :n)'),
                    {'t': tag, 'n': 'qq_puuttuu_kirjasammosta'})
            session.execute(text(
                'INSERT INTO suomisf.worktag (work_id, tag_id) '
                'VALUES (:w, :t)'), {'w': work, 't': tag})
            session.commit()
            expected = session.execute(text(no_link + """
                AND NOT EXISTS (SELECT 1 FROM suomisf.worktag t
                    WHERE t.work_id = w.id AND t.tag_id = :t)"""),
                {'t': tag}).scalar()
            response = api_client.post('/api/works/random/incomplete',
                                       data={'count': 100,
                                             'missing_fields':
                                                 ['kirjasampo_link']})
            assert response.status_code == 200
            assert response.data['total'] == expected
            assert expected < session.execute(text(no_link)).scalar()
            assert work not in {w['id'] for w in response.data['works']}
        finally:
            session.rollback()
            session.execute(text(
                'DELETE FROM suomisf.worktag WHERE work_id = :w '
                'AND tag_id = :t'), {'w': work, 't': tag})
            session.execute(text(
                "DELETE FROM suomisf.tag WHERE id = :t "
                "AND name = 'qq_puuttuu_kirjasammosta'"), {'t': tag})
            session.commit()
            session.close()

    def test_random_incomplete_with_missing_fields(self, api_client):
        """POST /api/works/random/incomplete with missing_fields filter."""
        response = api_client.post('/api/works/random/incomplete', data={
            'count': 5,
            'missing_fields': ['description', 'tags']
        })
        assert response.status_code == 200

        if response.status_code == 200:
            data = response.data
            if data is not None:
                # Endpoint returns {"works": [...], "total": N}
                assert isinstance(data, dict)
                assert isinstance(data.get('works'), list)

    def test_random_incomplete_invalid_count(self, api_client):
        """POST /api/works/random/incomplete with invalid count."""
        response = api_client.post('/api/works/random/incomplete', data={
            'count': 'invalid'
        })
        assert response.status_code == 400


class TestWorkShortsSave(BaseAPITest):
    """Tests for POST/PUT /api/works/shorts endpoint."""

    def test_save_work_shorts_post(self, admin_client):
        """POST /api/works/shorts processes request."""
        # Note: This endpoint may not require auth (no decorator in code)
        response = admin_client.post('/api/works/shorts', data={
            'work_id': COLLECTION_WORK_ID,
            'shorts': []
        })
        # Should process request
        assert response.status_code == 200

    def test_save_work_shorts_put(self, admin_client):
        """PUT /api/works/shorts processes request."""
        response = admin_client.put('/api/works/shorts', data={
            'work_id': COLLECTION_WORK_ID,
            'shorts': []
        })
        assert response.status_code == 200

    def test_save_work_shorts_invalid_work(self, admin_client):
        """POST /api/works/shorts with invalid work_id."""
        response = admin_client.post('/api/works/shorts', data={
            'work_id': 999999999,
            'shorts': []
        })
        assert response.status_code == 200

    def test_save_work_shorts_roundtrip(
            self, admin_client, snapshot_manager):
        """
        POST /api/works/shorts replaces the short list and
        GET /api/works/shorts/27 reflects the change.

        Uses work 27 'Yön ja päivän tarinoita' (12 shorts).
        Removes the last short, verifies, then restores the
        original list and verifies again.
        """
        snapshot = snapshot_manager.load_snapshot('work_shorts_27')
        assert snapshot is not None, \
            "Snapshot work_shorts_27 not found"
        original_ids = [
            s['id'] for s in snapshot['response']['data']
        ]
        assert len(original_ids) > 1, \
            "Snapshot must have at least 2 shorts"

        # Remove the last short
        reduced_ids = original_ids[:-1]
        r = admin_client.post('/api/works/shorts', data={
            'work_id': COLLECTION_WORK_ID,
            'shorts': reduced_ids
        })
        assert r.status_code == 200, (
            f"Save reduced list failed: {r.status_code}"
        )

        # Verify the short was removed
        got = admin_client.get(
            f'/api/works/shorts/{COLLECTION_WORK_ID}')
        got.assert_success()
        actual_ids = {int(s['id']) for s in got.data}
        assert actual_ids == {int(i) for i in reduced_ids}, (
            f"Expected {set(reduced_ids)}, got {actual_ids}"
        )

        # Restore original list
        r2 = admin_client.post('/api/works/shorts', data={
            'work_id': COLLECTION_WORK_ID,
            'shorts': original_ids
        })
        assert r2.status_code == 200, (
            f"Restore failed: {r2.status_code}"
        )

        # Verify restoration
        got2 = admin_client.get(
            f'/api/works/shorts/{COLLECTION_WORK_ID}')
        got2.assert_success()
        final_ids = {int(s['id']) for s in got2.data}
        assert final_ids == {int(i) for i in original_ids}, (
            f"Expected {set(original_ids)}, got {final_ids}"
        )


    def test_save_work_shorts_order(
            self, admin_client, snapshot_manager):
        """
        POST /api/works/shorts persists order and both endpoints
        return shorts in the saved order.

        Uses work 27 (COLLECTION_WORK_ID, 12 shorts).
        Rotates the list so the last short becomes first, then
        verifies:
          - GET /api/works/shorts/27 returns shorts in the new order
          - GET /api/works/27  returns stories in the same order
        Finally restores the original order.

        This specifically tests the work_shortstory VIEW ordering fix:
        Work.stories must be ordered by EditionShortStory.order_num.
        """
        snapshot = snapshot_manager.load_snapshot('work_shorts_27')
        assert snapshot is not None, \
            "Snapshot work_shorts_27 not found"
        original_ids = [
            int(s['id'])
            for s in snapshot['response']['data']
        ]
        assert len(original_ids) >= 2, \
            "Need at least 2 shorts to test reordering"

        # Rotate: move the last short to the front
        rotated_ids = [original_ids[-1]] + original_ids[:-1]
        assert rotated_ids != original_ids, "Rotation must change order"

        # Save with rotated order
        r = admin_client.post('/api/works/shorts', data={
            'work_id': COLLECTION_WORK_ID,
            'shorts': rotated_ids
        })
        assert r.status_code == 200, (
            f"Save rotated order failed: {r.status_code}"
        )

        # --- Verify via GET /api/works/shorts/{id} ---
        shorts_resp = admin_client.get(
            f'/api/works/shorts/{COLLECTION_WORK_ID}'
        )
        shorts_resp.assert_success()
        returned_ids = [int(s['id']) for s in shorts_resp.data]
        assert returned_ids == rotated_ids, (
            f"edition_shorts order mismatch:\n"
            f"  expected {rotated_ids}\n"
            f"  got      {returned_ids}"
        )

        # --- Verify via GET /api/works/{id} stories field ---
        work_resp = admin_client.get(
            f'/api/works/{COLLECTION_WORK_ID}'
        )
        work_resp.assert_success()
        work_story_ids = [
            int(s['id'])
            for s in work_resp.data.get('stories', [])
        ]
        assert work_story_ids == rotated_ids, (
            f"Work.stories order mismatch:\n"
            f"  expected {rotated_ids}\n"
            f"  got      {work_story_ids}"
        )

        # --- Restore original order ---
        r2 = admin_client.post('/api/works/shorts', data={
            'work_id': COLLECTION_WORK_ID,
            'shorts': original_ids
        })
        assert r2.status_code == 200, (
            f"Restore original order failed: {r2.status_code}"
        )

        # Verify restoration (order, not just set)
        final_resp = admin_client.get(
            f'/api/works/shorts/{COLLECTION_WORK_ID}'
        )
        final_resp.assert_success()
        final_ids = [int(s['id']) for s in final_resp.data]
        assert final_ids == original_ids, (
            f"Restored order mismatch:\n"
            f"  expected {original_ids}\n"
            f"  got      {final_ids}"
        )


class TestWorkTagsLifecycle(BaseAPITest):
    """Full lifecycle test for work tags."""

    def test_work_tag_add_remove_cycle(self, admin_client, api_client):
        """Add tag to work, verify, then remove."""
        work_id = BASIC_WORK_ID
        tag_id = TAG_ID

        # Step 1: Get work to check initial tags
        get_resp = api_client.get(f'/api/works/{work_id}')
        get_resp.assert_success()

        work = get_resp.data
        initial_tag_ids = {t['id'] for t in work.get('tags', [])}

        # Step 2: Add tag (if not already present)
        if tag_id not in initial_tag_ids:
            add_resp = admin_client.put(f'/api/work/{work_id}/tags/{tag_id}')
            if add_resp.status_code == 200:
                # Verify tag was added
                get_resp2 = api_client.get(f'/api/works/{work_id}')
                get_resp2.assert_success()
                tag_ids = {t['id'] for t in get_resp2.data.get('tags', [])}
                assert tag_id in tag_ids, "Tag should be added"

                # Step 3: Remove tag
                remove_resp = admin_client.delete(
                    f'/api/work/{work_id}/tags/{tag_id}'
                )
                if remove_resp.status_code == 200:
                    # Verify tag was removed
                    get_resp3 = api_client.get(f'/api/works/{work_id}')
                    get_resp3.assert_success()
                    tag_ids = {t['id'] for t in get_resp3.data.get('tags', [])}
                    assert tag_id not in tag_ids, "Tag should be removed"


# Work 164 (Vanha koira): author_str "Vuorela, Ville & Hiltunen, Petri"
# names its authors in the credited order; the database returns its
# workcontributor rows the other way round (and alphabetically too).
CREDITED_ORDER_WORK_ID = 164


def test_book_lists_give_authors_in_the_credited_order(admin_client):
    rows = admin_client.get(
        '/api/bookindex?title=Vanha+koira&rows=200&page=1&sort=author'
    ).json['works']
    row = next(r for r in rows if r['id'] == CREDITED_ORDER_WORK_ID)
    assert [a['name'] for a in row['authors']] == \
        ['Vuorela, Ville', 'Hiltunen, Petri']


def test_saving_a_work_keeps_its_author_order(admin_client):
    work = admin_client.get(f'/api/works/{CREDITED_ORDER_WORK_ID}').json
    assert work['author_str'] == 'Vuorela, Ville & Hiltunen, Petri'
    resp = admin_client.put('/api/works', data={'data': work})
    assert resp.status_code == 200, resp.data
    work = admin_client.get(f'/api/works/{CREDITED_ORDER_WORK_ID}').json
    assert work['author_str'] == 'Vuorela, Ville & Hiltunen, Petri'


def test_ordered_authors_follow_author_str_whatever_the_row_order():
    """ The database may return the authors in any order (production gave
    "Terhi Rannela, Anneli Kanto" for "Kanto, Anneli & Rannela, Terhi"). """
    from types import SimpleNamespace
    from app.orm_decl import Work
    person = lambda name: SimpleNamespace(name=name)  # noqa: E731
    work = SimpleNamespace(
        author_str='Kanto, Anneli & Rannela, Terhi',
        authors=[person('Uusi, Tekijä'), person('Rannela, Terhi'),
                 person('Kanto, Anneli')])
    assert [p.name for p in Work.ordered_authors.fget(work)] == \
        ['Kanto, Anneli', 'Rannela, Terhi', 'Uusi, Tekijä']
    work.author_str = None
    assert [p.name for p in Work.ordered_authors.fget(work)] == \
        ['Kanto, Anneli', 'Rannela, Terhi', 'Uusi, Tekijä']


# Work 6876 (Tarinoita muumilaaksosta), a Kokoomateos: 11 tags of its own,
# 38 different ones on its parts (54 with repeats), 9 of those shared.
OMNIBUS_WITH_TAGS = 6876


def test_omnibus_shows_its_parts_tags_once(admin_client):
    """ Issue #111: a Kokoomateos's parts' tags, each once and none it has
    itself; its own tags stay as they are (the form saves those). """
    work = admin_client.get(f'/api/works/{OMNIBUS_WITH_TAGS}').json
    own = [t['id'] for t in work['tags']]
    parts = [t['id'] for t in work['parts_tags']]
    assert len(own) == 11
    assert len(parts) == len(set(parts)) == 38 - 9
    assert not set(own) & set(parts)
    assert set(work['parts_tags'][0]) == {'id', 'name', 'type'}


def test_other_works_have_no_parts_tags(admin_client):
    assert admin_client.get(f'/api/works/{BASIC_WORK_ID}').json[
        'parts_tags'] == []
