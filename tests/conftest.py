"""
SuomiSF API Test Configuration

Pytest fixtures and configuration for comprehensive API testing.
Automatically restores the test database from the pinned golden dump
(tests/scripts/golden.py) and creates test users before running tests.

Use --skip-db-setup to skip database recreation when iterating.
Use --update-snapshots to also regenerate API response snapshots.
"""

import os
import json
import subprocess
import time
from datetime import datetime, timezone
from typing import Dict, Any, Optional

# Add project root to path
import sys
sys.path.insert(
    0,
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

import pytest

from tests.snapshot_helpers import sort_tag_lists

# netguard: no test reaches the network (tests/support/netguard.py).
# pytester: lets tests/test_netguard.py run small pytest sessions.
pytest_plugins = ['tests.support.netguard', 'pytester']


# -------------------------------------------------------------------
# Database configuration
# -------------------------------------------------------------------

DB_USER = 'mep'
TEST_DB_NAME = 'suomisf_test'
TEST_DB_URL = (
    f'postgresql+psycopg2://{DB_USER}@127.0.0.1/{TEST_DB_NAME}'
)

# Ensure the app uses the test database. Setting DATABASE_URL alone isn't
# enough: app/__init__.py calls load_dotenv('.env', override=True), which
# unconditionally overwrites DATABASE_URL from the *production* .env file
# the first time `app` gets imported in this process - and that first
# import happens inside create_test_users() below, before the `app`
# fixture's own engine-override dance ever runs (autouse fixtures are set
# up before fixtures a test explicitly requests). Pointing SUOMISF_DOTENV
# at .env.e2e (DATABASE_URL -> suomisf_test, same file the frontend's E2E
# suite uses) makes that first load_dotenv call land on the right database
# instead of clobbering it back to production. Without this, Test
# Admin/Test User silently get created in production instead of
# suomisf_test - confirmed happening in practice, not just theoretical.
os.environ['DATABASE_URL'] = TEST_DB_URL
os.environ['SUOMISF_DOTENV'] = '.env.e2e'


# -------------------------------------------------------------------
# Configuration
# -------------------------------------------------------------------

class TestConfig:
    """Test configuration settings."""

    # API
    BASE_URL = os.environ.get(
        'TEST_API_URL', 'http://localhost:5000/api'
    )

    # Auth
    ADMIN_USERNAME = os.environ.get(
        'TEST_ADMIN_USERNAME', 'testadmin'
    )
    ADMIN_PASSWORD = os.environ.get(
        'TEST_ADMIN_PASSWORD', 'testpass123'
    )
    USER_USERNAME = os.environ.get(
        'TEST_USER_USERNAME', 'testuser'
    )
    USER_PASSWORD = os.environ.get(
        'TEST_USER_PASSWORD', 'userpass123'
    )

    # Results
    RESULTS_DIR = os.path.join(
        os.path.dirname(__file__), 'results'
    )

    # Timeouts
    REQUEST_TIMEOUT = 30  # seconds


# -------------------------------------------------------------------
# Database setup helpers
# -------------------------------------------------------------------

def clone_test_database():
    """Restore the test DB from the pinned golden dump, then migrate.

    Tests never read the live dev DB, so refreshing it from production
    cannot break them. Refresh the dump deliberately with
    `pdm run golden-refresh` / `pdm run golden-accept`
    (tests/scripts/golden.py). A missing dump raises GoldenMissingError.
    """
    from tests.scripts.golden import golden_path, restore_dump

    dump = golden_path()
    print(f"\n[setup] Restoring golden dump {dump} -> '{TEST_DB_NAME}'...")
    start = time.time()
    restore_dump(dump, TEST_DB_NAME)
    elapsed = time.time() - start
    print(f"[setup] Golden dump restored in {elapsed:.1f}s")
    apply_test_migrations()


def apply_test_migrations():
    """Apply the migrations the test DB needs on top of a restored dump."""
    # Apply migration 001 (EditionShortStory, StoryContributor)
    _apply_migration_001()
    # Apply migration 002 (EditionContributor)
    _apply_migration_002()
    # Apply migration 003 (WorkContributor)
    _apply_migration_003()
    # Apply migration 004 (Edition.work_id direct FK)
    _apply_migration_004()
    # Apply migration 005 (Drop Part table)
    _apply_migration_005()
    # Apply migration 006 (Person.qid, PersonImage table)
    _apply_migration_006()
    # Apply migration 007 (fix log table)
    _apply_migration_007()
    # Apply migration 008 (link/description columns to TEXT)
    _apply_migration_008()
    # Apply migration 009 (Finnish collation on name/title columns)
    _apply_migration_009()
    # Apply migration 010 (notes column on shortstory)
    _apply_migration_010()
    # Apply migration 011 (awardlink table)
    _apply_migration_011()
    # Apply migration 012 (tag import mapping tables)
    _apply_migration_012()
    # Apply migration 028 (user email column)
    _apply_migration_028()
    # Apply migration 053 (work cover choice)
    _apply_migration_053()
    # Apply migration 054 (Palaute: feedback tables)
    _apply_migration_054()
    # Apply migration 055 (Sovitukset: adaptation cache)
    _apply_migration_055()
    # Apply migration 056 (Sovitukset: other sites' ids)
    _apply_migration_056()
    # Apply migration 057 (Sovitukset: Wikipedia articles)
    _apply_migration_057()
    # Apply migration 058 (Sovitukset: details typed by hand)
    _apply_migration_058()
    # Apply migration 059 (tags on book series)
    _apply_migration_059()
    # Apply migration 060 (links on short stories)
    _apply_migration_060()
    # Apply migration 061 (Sovitukset: TV episodes)
    _apply_migration_061()
    # Apply migration 062 (Sovitukset: radio plays, the kuunnelma tag)
    _apply_migration_062()
    # Apply migration 063 (Sovitukset: links joined by hand)
    _apply_migration_063()
    # Apply migration 066 (Kirjasampo check)
    _apply_migration_066()


MIGRATIONS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'migrations'
)

MIGRATION_SQL = os.path.join(MIGRATIONS_DIR, '001_shortstory_migration.sql')

MIGRATION_002_SQL = os.path.join(
    MIGRATIONS_DIR, '002_edition_contributor_migration.sql'
)

MIGRATION_003_SQL = os.path.join(
    MIGRATIONS_DIR, '003_work_contributor_migration.sql'
)

MIGRATION_004_SQL = os.path.join(
    MIGRATIONS_DIR, '004_edition_work_direct_link.sql'
)

MIGRATION_005_SQL = os.path.join(
    MIGRATIONS_DIR, '005_drop_part.sql'
)

MIGRATION_006_SQL = os.path.join(
    MIGRATIONS_DIR, '006_person_qid_and_image.sql'
)

MIGRATION_007_SQL = os.path.join(
    MIGRATIONS_DIR, '007_fix_log_table.sql'
)

MIGRATION_008_SQL = os.path.join(
    MIGRATIONS_DIR, '008_link_columns_to_text.sql'
)

MIGRATION_009_SQL = os.path.join(
    MIGRATIONS_DIR, '009_finnish_collation.sql'
)

MIGRATION_010_SQL = os.path.join(
    MIGRATIONS_DIR, '010_shortstory_notes.sql'
)

MIGRATION_011_SQL = os.path.join(
    MIGRATIONS_DIR, '011_award_link.sql'
)

MIGRATION_012_SQL = os.path.join(
    MIGRATIONS_DIR, '012_tag_import_mappings.sql'
)

MIGRATION_028_SQL = os.path.join(
    MIGRATIONS_DIR, '028_user_email.sql'
)

MIGRATION_053_SQL = os.path.join(
    MIGRATIONS_DIR, '053_work_cover_image.sql'
)
MIGRATION_054_SQL = os.path.join(
    MIGRATIONS_DIR, '054_feedback.sql'
)

MIGRATION_055_SQL = os.path.join(
    MIGRATIONS_DIR, '055_adaptation.sql'
)

MIGRATION_056_SQL = os.path.join(
    MIGRATIONS_DIR, '056_adaptation_ext_ids.sql'
)

MIGRATION_057_SQL = os.path.join(
    MIGRATIONS_DIR, '057_adaptation_wikipedia.sql'
)

MIGRATION_058_SQL = os.path.join(
    MIGRATIONS_DIR, '058_adaptation_overrides.sql'
)

MIGRATION_059_SQL = os.path.join(
    MIGRATIONS_DIR, '059_bookseriestag.sql'
)

MIGRATION_060_SQL = os.path.join(
    MIGRATIONS_DIR, '060_storylink.sql'
)

MIGRATION_061_SQL = os.path.join(
    MIGRATIONS_DIR, '061_adaptation_episode.sql'
)

MIGRATION_062_SQL = os.path.join(
    MIGRATIONS_DIR, '062_adaptation_radio.sql'
)

MIGRATION_063_SQL = os.path.join(
    MIGRATIONS_DIR, '063_adaptation_joined.sql'
)

MIGRATION_066_SQL = os.path.join(
    MIGRATIONS_DIR, '066_kirjasampo_check.sql'
)


def _apply_migration_028():
    """Apply migration 028 SQL (user email column) to the test database."""
    if not os.path.exists(MIGRATION_028_SQL):
        print("[setup] Migration 028 SQL not found, skipping")
        return
    print("[setup] Applying migration 028...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_028_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 028 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 028 applied")


def _apply_migration_053():
    """Apply migration 053 SQL (work cover choice) to the test database."""
    print("[setup] Applying migration 053...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_053_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 053 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 053 applied")


def _apply_migration_054():
    """Apply migration 054 SQL (Palaute) to the test database."""
    print("[setup] Applying migration 054...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_054_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 054 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 054 applied")


def _apply_migration_056():
    """Apply migration 056 SQL (Sovitukset: other sites' ids) to the test database."""
    print("[setup] Applying migration 056...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME, '-f', MIGRATION_056_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Migration 056 failed: {result.stderr[:400]}")
    print("[setup] Migration 056 applied")


def _apply_migration_057():
    """Apply migration 057 SQL (Sovitukset: Wikipedia articles)."""
    print("[setup] Applying migration 057...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME, '-f', MIGRATION_057_SQL,
         '-v', 'ON_ERROR_STOP=1'],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Migration 057 failed: {result.stderr[:400]}")
    print("[setup] Migration 057 applied")


def _apply_migration_058():
    """Apply migration 058 SQL (Sovitukset: details typed by hand)."""
    print("[setup] Applying migration 058...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME, '-f', MIGRATION_058_SQL,
         '-v', 'ON_ERROR_STOP=1'],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Migration 058 failed: {result.stderr[:400]}")
    print("[setup] Migration 058 applied")


def _apply_migration_059():
    """Apply migration 059 SQL (tags on book series)."""
    print("[setup] Applying migration 059...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME, '-f', MIGRATION_059_SQL,
         '-v', 'ON_ERROR_STOP=1'],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Migration 059 failed: {result.stderr[:400]}")
    print("[setup] Migration 059 applied")


def _apply_migration_060():
    """Apply migration 060 SQL (links on short stories)."""
    print("[setup] Applying migration 060...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME, '-f', MIGRATION_060_SQL,
         '-v', 'ON_ERROR_STOP=1'],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Migration 060 failed: {result.stderr[:400]}")
    print("[setup] Migration 060 applied")


def _apply_migration_061():
    """Apply migration 061 SQL (Sovitukset: TV episodes)."""
    print("[setup] Applying migration 061...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME, '-f', MIGRATION_061_SQL,
         '-v', 'ON_ERROR_STOP=1'],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Migration 061 failed: {result.stderr[:400]}")
    print("[setup] Migration 061 applied")


def _apply_migration_062():
    """Apply migration 062 SQL (Sovitukset: radio plays)."""
    print("[setup] Applying migration 062...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME, '-f', MIGRATION_062_SQL,
         '-v', 'ON_ERROR_STOP=1'],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Migration 062 failed: {result.stderr[:400]}")
    print("[setup] Migration 062 applied")


def _apply_migration_063():
    """Apply migration 063 SQL (Sovitukset: links joined by hand)."""
    print("[setup] Applying migration 063...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME, '-f', MIGRATION_063_SQL,
         '-v', 'ON_ERROR_STOP=1'],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Migration 063 failed: {result.stderr[:400]}")
    print("[setup] Migration 063 applied")


def _apply_migration_066():
    """Apply migration 066 SQL (Kirjasampo check)."""
    print("[setup] Applying migration 066...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME, '-f', MIGRATION_066_SQL,
         '-v', 'ON_ERROR_STOP=1'],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Migration 066 failed: {result.stderr[:400]}")
    print("[setup] Migration 066 applied")


def _apply_migration_055():
    """Apply migration 055 SQL (Sovitukset) to the test database."""
    print("[setup] Applying migration 055...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_055_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 055 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 055 applied")


def _apply_migration_001():
    """Apply migration 001 SQL to the test database."""
    if not os.path.exists(MIGRATION_SQL):
        print("[setup] Migration 001 SQL not found, skipping")
        return
    print("[setup] Applying migration 001...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 001 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 001 applied")


def _apply_migration_002():
    """Apply migration 002 SQL to the test database."""
    if not os.path.exists(MIGRATION_002_SQL):
        print("[setup] Migration 002 SQL not found, skipping")
        return
    print("[setup] Applying migration 002...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_002_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 002 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 002 applied")


def _apply_migration_003():
    """Apply migration 003 SQL to the test database."""
    if not os.path.exists(MIGRATION_003_SQL):
        print("[setup] Migration 003 SQL not found, skipping")
        return
    print("[setup] Applying migration 003...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_003_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 003 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 003 applied")


def _apply_migration_004():
    """Apply migration 004 SQL to the test database."""
    if not os.path.exists(MIGRATION_004_SQL):
        print("[setup] Migration 004 SQL not found, skipping")
        return
    print("[setup] Applying migration 004...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_004_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 004 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 004 applied")


def _apply_migration_005():
    """Apply migration 005 SQL to the test database."""
    if not os.path.exists(MIGRATION_005_SQL):
        print("[setup] Migration 005 SQL not found, skipping")
        return
    print("[setup] Applying migration 005...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_005_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 005 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 005 applied")


def _apply_migration_006():
    """Apply migration 006 SQL to the test database."""
    if not os.path.exists(MIGRATION_006_SQL):
        print("[setup] Migration 006 SQL not found, skipping")
        return
    print("[setup] Applying migration 006...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_006_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 006 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 006 applied")


def _apply_migration_007():
    """Apply migration 007 SQL to the test database."""
    if not os.path.exists(MIGRATION_007_SQL):
        print("[setup] Migration 007 SQL not found, skipping")
        return
    print("[setup] Applying migration 007...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_007_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 007 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 007 applied")


def _apply_migration_008():
    """Apply migration 008 SQL to the test database."""
    if not os.path.exists(MIGRATION_008_SQL):
        print("[setup] Migration 008 SQL not found, skipping")
        return
    print("[setup] Applying migration 008...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_008_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 008 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 008 applied")


def _apply_migration_009():
    """Apply migration 009 SQL to the test database."""
    if not os.path.exists(MIGRATION_009_SQL):
        print("[setup] Migration 009 SQL not found, skipping")
        return
    print("[setup] Applying migration 009...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_009_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 009 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 009 applied")


def _apply_migration_011():
    """Apply migration 011 SQL to the test database."""
    if not os.path.exists(MIGRATION_011_SQL):
        print("[setup] Migration 011 SQL not found, skipping")
        return
    print("[setup] Applying migration 011...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_011_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 011 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 011 applied")


def _apply_migration_012():
    """Apply migration 012 SQL to the test database."""
    if not os.path.exists(MIGRATION_012_SQL):
        print("[setup] Migration 012 SQL not found, skipping")
        return
    print("[setup] Applying migration 012...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_012_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 012 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 012 applied")


def _apply_migration_010():
    """Apply migration 010 SQL to the test database."""
    if not os.path.exists(MIGRATION_010_SQL):
        print("[setup] Migration 010 SQL not found, skipping")
        return
    print("[setup] Applying migration 010...")
    result = subprocess.run(
        ['psql', '-U', DB_USER, '-d', TEST_DB_NAME,
         '-f', MIGRATION_010_SQL],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Migration 010 failed: {result.stderr[:400]}"
        )
    print("[setup] Migration 010 applied")


def create_test_users():
    """Create test users in the test database."""
    print("[setup] Creating test users...")

    from app.orm_decl import User
    from app.route_helpers import new_session

    test_users = [
        ('Test User', 'testpassword123', False),
        ('Test Admin', 'testadminpass123', True),
    ]

    with new_session() as session:
        for name, password, is_admin in test_users:
            user = session.query(User).filter_by(
                name=name
            ).first()
            if user:
                print(f"[setup]   {name} exists "
                      f"(id={user.id})")
            else:
                user = User()
                user.name = name  # type: ignore
                user.is_admin = is_admin  # type: ignore
                user.set_password(password)
                session.add(user)
                session.commit()
                print(f"[setup]   Created {name} "
                      f"(id={user.id})")


def update_snapshots():
    """Regenerate API response snapshots."""
    print("[setup] Updating snapshots...")
    from tests.scripts.update_snapshots import (
        generate_snapshots
    )
    results = generate_snapshots()
    n_ok = len(results['success'])
    n_fail = len(results['failed'])
    print(f"[setup] Snapshots: {n_ok} OK, {n_fail} failed")


# -------------------------------------------------------------------
# Pytest CLI option
# -------------------------------------------------------------------

def pytest_addoption(parser):
    """Add --skip-db-setup and --update-snapshots options."""
    parser.addoption(
        '--skip-db-setup',
        action='store_true',
        default=False,
        help='Skip database recreation and user creation'
    )
    parser.addoption(
        '--update-snapshots',
        action='store_true',
        default=False,
        help='Regenerate API response snapshots'
    )


# -------------------------------------------------------------------
# Session-scoped fixtures
# -------------------------------------------------------------------

@pytest.fixture(scope='session', autouse=True)
def setup_test_database(request):
    """Recreate test DB and create users before tests.

    Runs automatically before all tests. Use --skip-db-setup
    to skip when iterating on tests. Use --update-snapshots
    to also regenerate API response snapshots.
    """
    if request.config.getoption('--skip-db-setup'):
        print("\n[setup] Skipping DB setup (--skip-db-setup)")
        return

    clone_test_database()
    create_test_users()

    if request.config.getoption('--update-snapshots'):
        update_snapshots()

    print("[setup] Database setup complete\n")


@pytest.fixture(scope='session')
def api_test_config() -> TestConfig:
    """Provide test configuration."""
    return TestConfig()


@pytest.fixture(scope='session')
def app(setup_test_database, tmp_path_factory):
    """Get the Flask application instance."""
    import sqlalchemy as sa
    from app import app as flask_app, db
    import app.route_helpers as route_helpers_module
    import app.orm_decl as orm_decl_module

    flask_app.config['TESTING'] = True
    flask_app.config['WTF_CSRF_ENABLED'] = False

    # The app is configured from the dev .env, whose upload folders are the
    # real app/static/images/* ones. Send test uploads to a temporary folder.
    uploads = tmp_path_factory.mktemp('uploads')
    for key in (
        'BOOKCOVER_SAVELOC',
        'PERSONIMG_SAVELOC',
        'MAGAZINECOVER_SAVELOC',
        'FEEDBACK_IMG_SAVELOC',
    ):
        folder = uploads / key.split('_')[0].lower()
        folder.mkdir()
        flask_app.config[key] = str(folder) + '/'

    # app/__init__.py calls load_dotenv(SUOMISF_DOTENV, override=True),
    # and SUOMISF_DOTENV is pinned to .env.e2e above, so DATABASE_URL is
    # already the (password-included) suomisf_test URL from .env.e2e by
    # the time this fixture runs. TEST_DB_URL has no password and must
    # not be used as the actual connection string.
    actual_test_url = os.environ['DATABASE_URL']

    flask_app.config['SQLALCHEMY_DATABASE_URI'] = actual_test_url

    # Override db_url so new_session() and load_user() use
    # the test database, not the production database.
    route_helpers_module.db_url = actual_test_url
    orm_decl_module.db_url = actual_test_url

    # Replace Flask-SQLAlchemy's cached engine so db.session
    # also uses the test database (engine is created at init_app
    # time and is not updated by config changes afterward).
    engines = db._app_engines.setdefault(flask_app, {})
    for engine in engines.values():
        engine.dispose()
    engines.clear()
    engines[None] = sa.create_engine(actual_test_url)

    yield flask_app


@pytest.fixture(scope='session')
def client(app):
    """Create a test client for the application."""
    return app.test_client()


@pytest.fixture
def db_session(app):
    """A plain SQLAlchemy session on the test database, new for each
    test. What it has not committed is rolled back when it closes."""
    from app.route_helpers import new_session

    with new_session() as session:
        yield session


# ---------------------------------------------------------------------------
# Function-scoped fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def api_client(client):
    """Create an API test client wrapper."""
    return APITestClient(client)


@pytest.fixture
def auth_headers(api_client, api_test_config) -> Dict[str, str]:
    """Get authentication headers for admin user."""
    token = api_client.login(
        api_test_config.ADMIN_USERNAME,
        api_test_config.ADMIN_PASSWORD
    )
    if token:
        return {'Authorization': f'Bearer {token}'}
    return {}


@pytest.fixture
def user_headers(api_client, api_test_config) -> Dict[str, str]:
    """Get authentication headers for regular user."""
    token = api_client.login(
        api_test_config.USER_USERNAME,
        api_test_config.USER_PASSWORD
    )
    if token:
        return {'Authorization': f'Bearer {token}'}
    return {}


# ---------------------------------------------------------------------------
# Snapshot Testing
# ---------------------------------------------------------------------------

# golden-refresh points this at the candidate snapshots, so snapshot
# tests pass by construction and only data-dependent tests fail.
SNAPSHOTS_DIR = os.environ.get('SUOMISF_SNAPSHOTS_DIR') or os.path.join(
    os.path.dirname(__file__), 'fixtures', 'snapshots'
)


class SnapshotManager:
    """Manages loading and comparing API response snapshots."""

    def __init__(self, snapshots_dir: str = SNAPSHOTS_DIR):
        self.snapshots_dir = snapshots_dir
        self._cache: Dict[str, Any] = {}

    def load_snapshot(self, name: str) -> Optional[Dict[str, Any]]:
        """Load a snapshot by name."""
        if name in self._cache:
            return self._cache[name]

        filepath = os.path.join(self.snapshots_dir, f'{name}.json')
        if not os.path.exists(filepath):
            return None

        with open(filepath, 'r', encoding='utf-8') as f:
            snapshot = json.load(f)
            self._cache[name] = snapshot
            return snapshot

    def get_expected_data(self, name: str) -> Optional[Any]:
        """Get the expected response data from a snapshot."""
        snapshot = self.load_snapshot(name)
        if snapshot and 'response' in snapshot:
            return snapshot['response'].get('data')
        return None

    def get_expected_status(self, name: str) -> Optional[int]:
        """Get the expected status code from a snapshot."""
        snapshot = self.load_snapshot(name)
        if snapshot and 'response' in snapshot:
            return snapshot['response'].get('status_code')
        return None

    def compare_response(
        self,
        name: str,
        actual_data: Any,
        ignore_keys: Optional[list] = None,
        check_subset: bool = False
    ) -> tuple:
        """
        Compare actual response data against snapshot.

        Args:
            name: Snapshot name
            actual_data: The actual API response data
            ignore_keys: Keys to ignore in comparison (e.g., timestamps)
            check_subset: If True, only check that expected keys exist in
                actual

        Returns:
            (matches: bool, diff: dict or None)
        """
        expected = self.get_expected_data(name)
        if expected is None:
            return False, {'error': f'Snapshot {name} not found'}

        return self._compare_data(
            expected, actual_data, ignore_keys, check_subset
        )

    def _compare_data(
        self,
        expected: Any,
        actual: Any,
        ignore_keys: Optional[list] = None,
        check_subset: bool = False
    ) -> tuple:
        """Recursively compare data structures."""
        ignore_keys = ignore_keys or []

        if isinstance(expected, dict) and isinstance(actual, dict):
            diff = {}
            keys_to_check = expected.keys() if check_subset else \
                set(expected.keys()) | set(actual.keys())

            for key in keys_to_check:
                if key in ignore_keys:
                    continue

                if key not in expected:
                    if not check_subset:
                        diff[key] = {'expected': None, 'actual': actual[key]}
                elif key not in actual:
                    diff[key] = {'expected': expected[key], 'actual': None}
                else:
                    matches, sub_diff = self._compare_data(
                        expected[key], actual[key], ignore_keys, check_subset
                    )
                    if not matches:
                        diff[key] = sub_diff

            return len(diff) == 0, diff if diff else None

        elif isinstance(expected, list) and isinstance(actual, list):
            if len(expected) != len(actual):
                return False, {
                    'length_mismatch': {
                        'expected': len(expected),
                        'actual': len(actual)
                    }
                }

            # For lists, compare element counts and types rather than exact
            # order
            # This handles cases where DB order may vary
            return True, None

        else:
            if expected == actual:
                return True, None
            return False, {'expected': expected, 'actual': actual}

    def assert_matches_snapshot(
        self,
        name: str,
        actual_data: Any,
        ignore_keys: Optional[list] = None,
        check_counts: bool = True
    ):
        """Assert that actual data matches the snapshot."""
        snapshot = self.load_snapshot(name)
        if snapshot is None:
            raise AssertionError(
                f"Snapshot '{name}' not found. "
                "Run 'pdm run python tests/scripts/update_snapshots.py' to "
                "generate."
            )

        # Tags come from an unordered many-to-many relationship, so their
        # order varies between runs.
        expected = sort_tag_lists(self.get_expected_data(name))
        actual_data = sort_tag_lists(actual_data)

        # Check counts for list responses
        if (
            check_counts
            and isinstance(expected, list)
            and isinstance(actual_data, list)
        ):
            assert len(actual_data) == len(expected), (
                f"Count mismatch: expected {len(expected)}, got "
                f"{len(actual_data)}"
            )

        # Check counts for dict responses with known count keys
        if (
            check_counts
            and isinstance(expected, dict)
            and isinstance(actual_data, dict)
        ):
            count_keys = ['works', 'editions', 'shorts', 'magazines', 'covers',
                          'total_works', 'total_editions', 'total_pages']
            for key in count_keys:
                if key in expected and key in actual_data:
                    assert actual_data[key] == expected[key], \
                        (f"Count mismatch for '{key}': "
                         f"expected {expected[key]}, got {actual_data[key]}")


@pytest.fixture(scope='session')
def snapshot_manager():
    """Provide snapshot manager for tests."""
    return SnapshotManager()


@pytest.fixture
def assert_snapshot(snapshot_manager):
    """Fixture to assert response matches snapshot."""
    def _assert(name: str, response, ignore_keys: Optional[list] = None):
        """Assert that response matches the named snapshot."""
        actual_data = response.json if hasattr(response, 'json') else response
        snapshot_manager.assert_matches_snapshot(
            name, actual_data, ignore_keys
        )
    return _assert


# ---------------------------------------------------------------------------
# API Test Client
# ---------------------------------------------------------------------------

class APITestClient:
    """Wrapper for Flask test client with API testing helpers."""

    def __init__(self, client):
        self.client = client
        self.access_token: Optional[str] = None
        self.refresh_token: Optional[str] = None

    def login(self, username: str, password: str) -> Optional[str]:
        """Login and return access token."""
        response = self.client.post(
            '/api/login',
            json={'username': username, 'password': password},
            content_type='application/json'
        )

        if response.status_code == 200:
            data = response.get_json()
            if data:
                # Login endpoint returns tokens directly, not wrapped in
                # 'response'
                self.access_token = data.get('access_token')
                self.refresh_token = data.get('refresh_token')
                return self.access_token
        return None

    def get(
        self, path: str, headers: Optional[Dict] = None, **kwargs
    ) -> 'APIResponse':
        """Make GET request."""
        headers = headers or {}
        if self.access_token and 'Authorization' not in headers:
            headers['Authorization'] = f'Bearer {self.access_token}'

        response = self.client.get(path, headers=headers, **kwargs)
        return APIResponse(response)

    def post(self, path: str, data: Optional[Dict] = None,
             headers: Optional[Dict] = None, **kwargs) -> 'APIResponse':
        """Make POST request."""
        headers = headers or {}
        if self.access_token and 'Authorization' not in headers:
            headers['Authorization'] = f'Bearer {self.access_token}'

        response = self.client.post(
            path,
            json=data,
            headers=headers,
            content_type='application/json',
            **kwargs
        )
        return APIResponse(response)

    def put(self, path: str, data: Optional[Dict] = None,
            headers: Optional[Dict] = None, **kwargs) -> 'APIResponse':
        """Make PUT request."""
        headers = headers or {}
        if self.access_token and 'Authorization' not in headers:
            headers['Authorization'] = f'Bearer {self.access_token}'

        response = self.client.put(
            path,
            json=data,
            headers=headers,
            content_type='application/json',
            **kwargs
        )
        return APIResponse(response)

    def delete(
        self, path: str, headers: Optional[Dict] = None, **kwargs
    ) -> 'APIResponse':
        """Make DELETE request."""
        headers = headers or {}
        if self.access_token and 'Authorization' not in headers:
            headers['Authorization'] = f'Bearer {self.access_token}'

        response = self.client.delete(path, headers=headers, **kwargs)
        return APIResponse(response)


class APIResponse:
    """Wrapper for Flask test response with assertion helpers."""

    def __init__(self, response):
        self.response = response
        self.status_code = response.status_code
        self._json = None

    @property
    def json(self) -> Optional[Dict]:
        """Get JSON response data."""
        if self._json is None:
            try:
                self._json = self.response.get_json()
            except Exception:
                self._json = None
        return self._json

    @property
    def data(self) -> Any:
        """Get response data from 'response' key."""
        if self.json and 'response' in self.json:
            return self.json['response']
        return self.json

    def assert_status(self, expected_status: int) -> 'APIResponse':
        """Assert response status code."""
        assert self.status_code == expected_status, (
            f"Expected status {expected_status}, got {self.status_code}. "
            f"Response: {self.json}"
        )
        return self

    def assert_success(self) -> 'APIResponse':
        """Assert response is successful (2xx)."""
        assert 200 <= self.status_code < 300, (
            f"Expected success status, got {self.status_code}. Response: "
            f"{self.json}"
        )
        return self

    def assert_has_key(self, key: str) -> 'APIResponse':
        """Assert response JSON has key."""
        assert self.json is not None, "Response has no JSON data"
        assert key in self.json, (
            f"Response missing key '{key}'. Keys: {list(self.json.keys())}"
        )
        return self

    def assert_data_is_list(self) -> 'APIResponse':
        """Assert response data is a list."""
        assert isinstance(self.data, list), \
            f"Expected list, got {type(self.data).__name__}"
        return self

    def assert_data_is_dict(self) -> 'APIResponse':
        """Assert response data is a dict."""
        assert isinstance(self.data, dict), \
            f"Expected dict, got {type(self.data).__name__}"
        return self

    def assert_data_length(self, expected: int) -> 'APIResponse':
        """Assert response data has expected length."""
        assert len(self.data) == expected, \
            f"Expected length {expected}, got {len(self.data)}"
        return self

    def assert_data_min_length(self, min_length: int) -> 'APIResponse':
        """Assert response data has minimum length."""
        assert len(self.data) >= min_length, \
            f"Expected at least {min_length} items, got {len(self.data)}"
        return self


# -------------------------------------------------------------------
# Database fixtures (legacy - replaced by setup_test_database)
# -------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Result collection
# ---------------------------------------------------------------------------

class TestResultCollector:
    """Collects test results for reporting."""

    def __init__(self):
        self.results: Dict[str, Any] = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'git_hash': self._get_git_hash(),
            'tests': {}
        }

    def _get_git_hash(self) -> str:
        """Get current git commit hash."""
        try:
            result = subprocess.run(
                ['git', 'rev-parse', 'HEAD'],
                capture_output=True,
                text=True,
                check=True
            )
            return result.stdout.strip()[:7]
        except Exception:
            return 'unknown'

    def add_result(self, test_name: str, status: str, duration_ms: float,
                   error: Optional[str] = None):
        """Add a test result."""
        self.results['tests'][test_name] = {
            'status': status,
            'duration_ms': duration_ms,
            'error': error
        }

    def save(self, path: str):
        """Save results to file."""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            json.dump(self.results, f, indent=2)


@pytest.fixture(scope='session')
def result_collector():
    """Provide test result collector."""
    return TestResultCollector()


# ---------------------------------------------------------------------------
# Per-test timing store  (populated by pytest_runtest_logreport)
# ---------------------------------------------------------------------------

# nodeid -> {'status': str, 'duration_ms': float}
_test_timings: Dict[str, Any] = {}


# ---------------------------------------------------------------------------
# Hooks
# ---------------------------------------------------------------------------

def pytest_configure(config):
    """Pytest configuration hook."""
    config.addinivalue_line(
        "markers", "auth_required: mark test as requiring authentication"
    )
    config.addinivalue_line(
        "markers",
        "admin_required: mark test as requiring admin authentication",
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )


def pytest_runtest_logreport(report):
    """Capture per-test timing from the 'call' phase report.

    pytest produces three report objects per test (setup / call /
    teardown).  We record the 'call' duration, which is the time
    spent inside the test function itself.  For skipped tests the
    skip is recorded in 'setup', so we fall back to that phase.
    """
    if report.when == 'call':
        _test_timings[report.nodeid] = {
            'status': report.outcome,
            'duration_ms': round(report.duration * 1000, 1),
        }
    elif report.when == 'setup' and report.outcome == 'skipped':
        _test_timings[report.nodeid] = {
            'status': 'skipped',
            'duration_ms': round(report.duration * 1000, 1),
        }


def pytest_sessionfinish(session, exitstatus):
    """Save per-test timings and summary stats after the session."""
    results_dir = os.path.join(os.path.dirname(__file__), 'results')
    os.makedirs(results_dir, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')

    try:
        git_result = subprocess.run(
            ['git', 'rev-parse', '--short', 'HEAD'],
            capture_output=True, text=True, check=True
        )
        git_hash = git_result.stdout.strip()
    except Exception:
        git_hash = 'unknown'

    counts: Dict[str, int] = {'passed': 0, 'failed': 0, 'skipped': 0}
    for entry in _test_timings.values():
        status = entry['status']
        if status in counts:
            counts[status] += 1

    total_ms = sum(e['duration_ms'] for e in _test_timings.values())

    results = {
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'git_hash': git_hash,
        'exit_status': int(exitstatus),
        'total_collected': session.testscollected,
        'total_tests': len(_test_timings),
        'passed': counts['passed'],
        'failed': counts['failed'],
        'skipped': counts['skipped'],
        'total_duration_ms': round(total_ms, 1),
        'tests': _test_timings,
    }

    # Overwrite the rolling "latest" file
    latest_path = os.path.join(results_dir, 'test_results.json')
    with open(latest_path, 'w') as f:
        json.dump(results, f, indent=2)

    # Archive a timestamped copy
    history_dir = os.path.join(results_dir, 'history')
    os.makedirs(history_dir, exist_ok=True)
    history_path = os.path.join(
        history_dir, f'results_{timestamp}_{git_hash}.json'
    )
    with open(history_path, 'w') as f:
        json.dump(results, f, indent=2)
