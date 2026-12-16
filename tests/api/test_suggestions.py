"""
Tests for POST /api/searchworks in the book suggestions' modes: facets
(the options still available, and the number of matching works, for the
new suggestions page) and random suggestions.
"""

from sqlalchemy import text

from app.route_helpers import new_session

SF = 5


def _count(sql, **params):
    session = new_session()
    try:
        return session.execute(text(sql), params).scalar()
    finally:
        session.close()


def _post(api_client, body):
    response = api_client.post('/api/searchworks', data=body)
    response.assert_status(200)
    return response.data


class TestSuggestionFacets:
    """The facet answer counts the matching works."""

    def test_total_counts_every_work_without_filters(self, api_client):
        data = _post(api_client, {'facets': True})
        assert data['total'] == _count('SELECT count(*) FROM work')

    def test_total_follows_genre_and_decade(self, api_client):
        sf = _post(api_client, {'facets': True, 'genre': [SF]})
        assert sf['total'] == _count(
            'SELECT count(DISTINCT work_id) FROM workgenre '
            'WHERE genre_id = :g', g=SF)
        eighties = _post(api_client, {'facets': True, 'genre': [SF],
                                      'decades': [1980]})
        assert eighties['total'] == _count(
            'SELECT count(DISTINCT w.id) FROM work w '
            'JOIN workgenre wg ON wg.work_id = w.id '
            'WHERE wg.genre_id = :g AND w.pubyear BETWEEN 1980 AND 1989',
            g=SF)
        assert 0 < eighties['total'] < sf['total']
        assert eighties['decades'] == [1980]

    def test_tag_counts_fit_inside_the_total(self, api_client):
        data = _post(api_client, {'facets': True, 'genre': [SF]})
        assert data['tags']
        assert max(data['tags'].values()) <= data['total']


class TestRandomSuggestions:
    """Ten random works that fit, never the excluded ones."""

    def test_random_ten_fit_and_exclude(self, api_client):
        first = _post(api_client, {'random': True, 'count': 10,
                                   'genre': [SF]})
        assert len(first) == 10
        assert all(any(g['id'] == SF for g in w['genres']) for w in first)
        seen = [w['id'] for w in first]
        again = _post(api_client, {'random': True, 'count': 10,
                                   'genre': [SF], 'exclude': seen})
        assert not set(seen) & {w['id'] for w in again}


class TestOwnedOnly:
    """ "Vain omistamani teokset": the wishlist (condition K0, id 6) is not
    owned. """

    OWNED_EDITION, OWNED_WORK = 2324, 2019
    WISHED_EDITION, WISHED_WORK = 86, 72

    def _user_books(self, rows):
        from app.orm_decl import User, UserBook
        session = new_session()
        try:
            uid = session.query(User).filter_by(name='Test User').one().id
            session.query(UserBook).filter(
                UserBook.user_id == uid,
                UserBook.edition_id.in_([self.OWNED_EDITION,
                                         self.WISHED_EDITION])).delete(
                    synchronize_session=False)
            for edition_id, condition in rows:
                session.add(UserBook(user_id=uid, edition_id=edition_id,
                                     condition_id=condition))
            session.commit()
            return uid
        finally:
            session.close()

    def test_owned_only_leaves_out_the_wishlist(self, api_client):
        uid = self._user_books([(self.OWNED_EDITION, 3),
                                (self.WISHED_EDITION, 6)])
        try:
            owned = {w['id'] for w in _post(
                api_client, {'owned': True, 'user_id': uid})}
            assert owned == {self.OWNED_WORK}
            # "not owned" (with a filter: alone it is refused) has the
            # wished-for work and not the owned one
            def not_owned(title):
                return {w['id'] for w in _post(api_client, {
                    'owned': False, 'user_id': uid, 'title': title})}
            assert self.WISHED_WORK in not_owned('Kiinalaisen koettelemukset')
            assert self.OWNED_WORK not in not_owned('Kuunsulka')
        finally:
            self._user_books([])


class TestRefusedSearches:
    """ A list search that narrows nothing would be every work (a worker
    hung 30 s on it): refused. Random suggestions and facets stay. """

    def test_a_list_without_filters_is_refused(self, api_client):
        for body in ({}, {'author': '', 'title': '', 'genre': []},
                     {'owned': False, 'user_id': 1}, {'exclude': [1, 2]}):
            response = api_client.post('/api/searchworks', data=body)
            assert response.status_code == 400, body
            assert 'hakuehto' in str(response.data)

    def test_a_body_that_is_no_object_is_refused(self, api_client):
        response = api_client.post('/api/searchworks', data=[1, 2])
        assert response.status_code == 400

    def test_one_filter_is_enough(self, api_client):
        works = _post(api_client, {'title': 'Pimeyden vasen'})
        assert any(w['title'] == 'Pimeyden vasen käsi' for w in works)

    def test_random_needs_no_filter_but_is_capped(self, api_client):
        assert len(_post(api_client, {'random': True, 'count': 3})) == 3
        assert len(_post(api_client, {'random': True,
                                      'count': 100000})) == 50

    def test_facets_need_no_filter(self, api_client):
        assert _post(api_client, {'facets': True})['total'] > 0


class TestYearAndTextTypes:
    """ The JSON may carry a year or title as a number: no 500 for it. """

    def test_a_year_may_be_a_number(self, api_client):
        works = _post(api_client, {'pubyear_first': 1969,
                                   'pubyear_last': 1969})
        assert works and all(w['pubyear'] == 1969 for w in works)
        assert _post(api_client, {'printyear_first': 2000,
                                  'printyear_last': 2000})

    def test_a_title_may_be_a_number(self, api_client):
        titles = {w['title'] for w in _post(api_client, {'title': 13})}
        assert {'13 kirousta', '13 lahjaa', '13 salaisuutta'} <= titles

    def test_a_year_that_is_no_number_does_not_count(self, api_client):
        for year in ('abc', [1969], {'a': 1}):
            response = api_client.post('/api/searchworks',
                                       data={'pubyear_first': year})
            assert response.status_code == 400, year
