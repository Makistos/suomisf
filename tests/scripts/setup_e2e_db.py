#!/usr/bin/env python3
"""
Clone the dev database into suomisf_test and ensure the E2E test accounts
(Test Admin / Test User) exist there, for the frontend Playwright suite's
global setup (suomisf-ui/tests/global-setup.ts).

Must be run with SUOMISF_DOTENV=.env.e2e in the environment. app/__init__.py
calls load_dotenv(..., override=True), which unconditionally sets
DATABASE_URL from whichever dotenv file it's told to read - if that's the
default .env (production), the *first* import of the `app` package in this
process (triggered inside create_test_users(), via clone_test_database's
sibling function) would bind to the production database instead of
suomisf_test. Pointing SUOMISF_DOTENV at .env.e2e (DATABASE_URL ->
suomisf_test) makes that first bind land on the right database instead.

Usage:
    SUOMISF_DOTENV=.env.e2e pdm run python tests/scripts/setup_e2e_db.py
"""

import os
import sys

if os.environ.get('SUOMISF_DOTENV') != '.env.e2e':
    sys.exit(
        "setup_e2e_db.py must be run with SUOMISF_DOTENV=.env.e2e set - "
        "see the module docstring for why."
    )

sys.path.insert(
    0,
    os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ),
)

from tests.conftest import clone_test_database, create_test_users  # noqa: E402

# .invalid is reserved by RFC 2606 to never resolve - safe for a fixture
# email that only needs to exist for the password-reset spec's lookup.
TEST_USER_EMAIL = 'test-user-e2e@example.invalid'


def ensure_test_user_email():
    from app import app, db
    from app.orm_decl import User

    with app.app_context():
        user = db.session.query(User).filter_by(name='Test User').first()
        if user and user.email != TEST_USER_EMAIL:
            user.email = TEST_USER_EMAIL  # type: ignore[assignment]
            db.session.commit()


# Sovitukset (suomisf-ui tests/anon/adaptations.spec.ts): adaptation links and
# rows for real works, as in suomisf-ui src/features/adaptations/utils/testdata.
E2E_LINK_NOTE = 'e2e-sovitukset'
E2E_LINKS = [
    (2949, 'https://www.themoviedb.org/movie/841'),
    (2949, 'https://www.imdb.com/title/tt0087182/'),
    (2950, 'https://www.themoviedb.org/movie/841'),
    (5332, 'https://www.themoviedb.org/movie/841'),
    (5332, 'https://www.themoviedb.org/tv/19566'),
    (3653, 'https://www.themoviedb.org/movie/694'),
    (3653, 'https://www.imdb.com/title/tt0081505/'),
    (3653, 'https://www.imdb.com/title/tt0118460/'),
    (4275, 'https://www.themoviedb.org/tv/2048'),
    (4275, 'https://www.themoviedb.org/movie/7453'),
    (3272, 'https://www.themoviedb.org/movie/608236'),
]
E2E_ADAPTATIONS = [
    dict(source_id='movie/841', kind='film', orig_title='Dune', title_fi='Dyyni', year_start=1984,
         directors=['David Lynch'], imdb_id='tt0087182'),
    dict(source_id='tv/19566', kind='tv', orig_title="Frank Herbert's Dune",
         title_fi='Frank Herbertin Dyyni', year_start=2000, year_end=2000, channels=['Syfy'],
         imdb_id='tt0142032'),
    dict(source_id='movie/694', kind='film', orig_title='The Shining', title_fi='Hohto',
         year_start=1980, directors=['Stanley Kubrick'], imdb_id='tt0081505'),
    dict(source_id='tv/2048', kind='tv', orig_title="The Hitchhiker's Guide to the Galaxy",
         title_fi='Linnunradan käsikirja liftareille', year_start=1981, year_end=1981,
         channels=['BBC Two']),
    dict(source_id='movie/7453', kind='film', orig_title="The Hitchhiker's Guide to the Galaxy",
         title_fi='Linnunradan käsikirja liftareille', year_start=2005,
         directors=['Garth Jennings']),
    dict(source_id='movie/278', kind='film',
         orig_title='The Shawshank Redemption',
         title_fi='Rita Hayworth – avain pakoon', year_start=1994,
         directors=['Frank Darabont'], imdb_id='tt0111161'),
    dict(source_id='movie/8204', kind='film', orig_title='The Spiderwick Chronicles',
         title_fi='Spiderwickin kronikat', year_start=2008, directors=['Mark Waters'],
         imdb_id='tt0416236'),
]
# A book series adaptation (suomisf-ui tests/admin/adaptation-series.spec.ts):
# Spiderwickin kronikat (375, sub-series 590) tagged elokuva with the film's
# TMDb and IMDb links; its book Haltijakirja (5250, already tagged elokuva)
# also links the film's TMDb page itself.
E2E_SERIES_ID = 375
E2E_SERIES_LINKS = [
    'https://www.themoviedb.org/movie/8204',
    'https://www.imdb.com/title/tt0416236/',
]
E2E_SERIES_WORK_LINKS = [(5250, 'https://www.themoviedb.org/movie/8204')]
# A short story adaptation (suomisf-ui tests/admin/adaptation-story.spec.ts):
# Rita Hayworth ja Shawshankin vankila (935, in the collection Kauhun
# vuodenajat 3658) tagged elokuva with the 1994 film's TMDb and IMDb links.
E2E_STORY_ID = 935
E2E_STORY_LINKS = [
    'https://www.themoviedb.org/movie/278',
    'https://www.imdb.com/title/tt0111161/',
]
ELOKUVA_TAG = 401


def seed_e2e_adaptations():
    """ Replaces the Sovitukset E2E links, rows and the series and story
    tags (movie/608236 stays unread). """
    import datetime
    from app import app, db
    from app.orm_decl import (Adaptation, BookseriesLink, BookseriesTag,
                              StoryLink, StoryTag, WorkLink)
    with app.app_context():
        db.session.query(WorkLink).filter_by(description=E2E_LINK_NOTE).delete()
        db.session.query(BookseriesLink).filter_by(
            description=E2E_LINK_NOTE).delete()
        db.session.query(BookseriesTag).filter_by(
            bookseries_id=E2E_SERIES_ID, tag_id=ELOKUVA_TAG).delete()
        db.session.query(StoryLink).filter_by(
            description=E2E_LINK_NOTE).delete()
        db.session.query(StoryTag).filter_by(
            shortstory_id=E2E_STORY_ID, tag_id=ELOKUVA_TAG).delete()
        ids = [a['source_id'] for a in E2E_ADAPTATIONS] + ['movie/608236']
        db.session.query(Adaptation).filter(
            Adaptation.source == 'tmdb', Adaptation.source_id.in_(ids)).delete(
                synchronize_session=False)
        for work_id, url in E2E_LINKS + E2E_SERIES_WORK_LINKS:
            db.session.add(WorkLink(work_id=work_id, link=url, description=E2E_LINK_NOTE))
        for url in E2E_SERIES_LINKS:
            db.session.add(BookseriesLink(bookseries_id=E2E_SERIES_ID,
                                          link=url, description=E2E_LINK_NOTE))
        db.session.add(BookseriesTag(bookseries_id=E2E_SERIES_ID,
                                     tag_id=ELOKUVA_TAG))
        for url in E2E_STORY_LINKS:
            db.session.add(StoryLink(shortstory_id=E2E_STORY_ID, link=url,
                                     description=E2E_LINK_NOTE))
        db.session.add(StoryTag(shortstory_id=E2E_STORY_ID,
                                tag_id=ELOKUVA_TAG))
        for fields in E2E_ADAPTATIONS:
            db.session.add(Adaptation(source='tmdb', fetched_at=datetime.datetime.now(), **fields))
        db.session.commit()


if __name__ == '__main__':
    clone_test_database()
    create_test_users()
    ensure_test_user_email()
    seed_e2e_adaptations()
    print("[setup_e2e_db] suomisf_test ready with E2E test accounts")
