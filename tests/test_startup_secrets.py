"""
The app must not start in production without its own secret keys: without
SECRET_KEY it would sign password-reset links with the default written in
config.py, which is public.

The app is started in a process of its own, with no .env file and a database
address nothing answers at, so no real settings or database are used.
"""
import os
import subprocess
import sys

import pytest

# config.DEFAULT_SECRET_KEY; not imported, since config reads the settings
# when it loads and here that would be before the app has loaded .env
PUBLIC_DEFAULT = 'you-will-never-guess'
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = {'SECRET_KEY': 'test-secret', 'JWT_SECRET_TOKEN': 'test-token'}
REFUSED = 'Not starting in production'


def _start(flask_env, keys):
    """Import the app as gunicorn does; returns the finished process."""
    env = {'PATH': os.environ['PATH'], 'FLASK_ENV': flask_env,
           'SUOMISF_DOTENV': os.devnull,
           'DATABASE_URL': 'postgresql://nobody@127.0.0.1:1/none', **keys}
    return subprocess.run([sys.executable, '-c', 'import app'], cwd=REPO,
                          env=env, capture_output=True, text=True,
                          timeout=60, check=False)


@pytest.mark.parametrize('keys,named', [
    ({'JWT_SECRET_TOKEN': 'test-token'}, ['SECRET_KEY']),
    ({**KEYS, 'SECRET_KEY': ''}, ['SECRET_KEY']),
    ({**KEYS, 'SECRET_KEY': PUBLIC_DEFAULT}, ['SECRET_KEY']),
    ({'SECRET_KEY': 'test-secret'}, ['JWT_SECRET_TOKEN']),
    ({}, ['SECRET_KEY', 'JWT_SECRET_TOKEN']),
], ids=['no secret key', 'empty', 'public default', 'no login key', 'neither'])
def test_production_does_not_start_without_its_keys(keys, named):
    process = _start('production', keys)
    assert process.returncode != 0
    error = process.stderr.strip().splitlines()[-1]
    assert REFUSED in error
    assert [key for key in KEYS if key in error] == named
    assert 'test-' not in process.stdout + process.stderr


@pytest.mark.parametrize('flask_env,keys', [
    ('production', KEYS), ('development', {}),
], ids=['production with keys', 'development without'])
def test_check_lets_others_start(flask_env, keys):
    process = _start(flask_env, keys)
    # got past the settings: the line that names the database is printed
    assert 'Db: postgresql://nobody' in process.stdout
    assert REFUSED not in process.stderr
