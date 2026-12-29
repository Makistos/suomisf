"""
The network guard (tests/support/netguard.py) and the helper for stubs
that follow a route (tests/support/stubs.py).

Nothing here uses the network. A refused call never leaves, and where
a call has to pass, a stand-in is put in place of the real function.
The guard as a pytest plugin is tried in small pytest sessions of
their own (`inner`), each in a temporary folder and a new process.
"""
import configparser
import socket
import sys
import types
from pathlib import Path

import pytest

from tests.support.netguard import (
    ORIGINALS,
    Attempt,
    NetGuard,
    NetworkRefused,
    describe,
    is_local,
)
from tests.support.stubs import patch_in_route_modules

ROOT = Path(__file__).resolve().parents[1]

# An address reserved for documentation, and a name that cannot exist.
OUTSIDE = '192.0.2.1'
NO_SUCH_NAME = 'example.invalid'


@pytest.fixture
def inner(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> pytest.Pytester:
    """A pytest project that loads the guard as this suite does."""
    monkeypatch.setenv('PYTHONPATH', str(ROOT))
    monkeypatch.delenv('SUOMISF_NETGUARD', raising=False)
    pytester.makeconftest("pytest_plugins = ['tests.support.netguard']\n")
    pytester.makeini(
        '[pytest]\nmarkers =\n    network: reaches the network\n')
    return pytester


SWALLOWED_ATTEMPT = f'''
    import socket


    def test_swallows_the_error():
        try:
            socket.create_connection(('{OUTSIDE}', 80), timeout=1)
        except OSError:
            pass


    def test_stays_at_home():
        pass
'''


def test_outside_address_is_refused_and_recorded() -> None:
    guard = NetGuard(current_test='tests/x.py::test_x')

    with pytest.raises(NetworkRefused, match='stub the call'):
        guard.check_connect(socket.AF_INET, (OUTSIDE, 80))

    assert guard.attempts == [
        Attempt('connect', f'{OUTSIDE}:80', 'tests/x.py::test_x')]
    # Code that expects a failed connection gets one.
    assert issubclass(NetworkRefused, OSError)


def test_name_lookup_is_refused_and_recorded() -> None:
    guard = NetGuard()

    with pytest.raises(NetworkRefused):
        guard.check_lookup(NO_SUCH_NAME)
    # connect() takes names as well and would look them up itself.
    with pytest.raises(NetworkRefused):
        guard.check_connect(socket.AF_INET, (NO_SUCH_NAME, 443))

    assert [(item.what, item.target) for item in guard.attempts] == [
        ('lookup', NO_SUCH_NAME), ('connect', f'{NO_SUCH_NAME}:443')]


def test_loopback_and_unix_sockets_pass() -> None:
    guard = NetGuard()

    guard.check_connect(socket.AF_INET, ('127.0.0.1', 5432))
    guard.check_connect(socket.AF_INET, ('localhost', 5001))
    guard.check_connect(socket.AF_INET6, ('::1', 5001, 0, 0))
    guard.check_connect(socket.AF_UNIX, '/tmp/suomisf.sock')
    guard.check_lookup('localhost')
    guard.check_lookup(None)
    guard.check_lookup('127.0.0.1')
    # An address written out needs no name server; connecting to it
    # is what gets refused.
    guard.check_lookup(OUTSIDE)

    assert guard.attempts == []


@pytest.mark.parametrize('host,expected', [
    ('localhost', True),
    ('LocalHost', True),
    (b'localhost', True),
    ('127.0.0.1', True),
    ('127.8.9.10', True),
    ('::1', True),
    ('::ffff:127.0.0.1', True),
    (OUTSIDE, False),
    ('::ffff:192.0.2.1', False),
    ('0.0.0.0', False),
    ('10.0.0.1', False),
    (NO_SUCH_NAME, False),
    ('localhost.example.invalid', False),
    (None, False),
])
def test_is_local(host: object, expected: bool) -> None:
    assert is_local(host) is expected


def test_an_inactive_guard_lets_everything_pass() -> None:
    guard = NetGuard(active=False)

    guard.check_connect(socket.AF_INET, (OUTSIDE, 80))
    guard.check_lookup(NO_SUCH_NAME)

    assert guard.attempts == []


def test_unreported_hands_each_attempt_out_once() -> None:
    guard = NetGuard()
    with pytest.raises(NetworkRefused):
        guard.check_lookup(NO_SUCH_NAME)

    assert [item.target for item in guard.unreported()] == [NO_SUCH_NAME]
    assert guard.unreported() == []
    assert len(guard.attempts) == 1


def test_describe_groups_attempts_by_target() -> None:
    attempts = [
        Attempt('lookup', 'b.invalid', 'tests/t.py::test_two'),
        Attempt('connect', f'{OUTSIDE}:80', 'tests/t.py::test_one'),
        Attempt('lookup', 'b.invalid', 'tests/t.py::test_one'),
        Attempt('lookup', 'b.invalid', ''),
    ]

    assert describe(attempts).splitlines() == [
        f'connect {OUTSIDE}:80 (1): tests/t.py::test_one',
        'lookup b.invalid (3): (outside a test), tests/t.py::test_one, '
        'tests/t.py::test_two',
    ]


def test_this_session_runs_behind_the_guard() -> None:
    assert set(ORIGINALS) == {'connect', 'connect_ex', 'getaddrinfo'}
    assert socket.getaddrinfo is not ORIGINALS['getaddrinfo']
    assert socket.socket.connect is not ORIGINALS['connect']
    assert socket.socket.connect_ex is not ORIGINALS['connect_ex']


def test_recorded_attempt_fails_a_test_that_caught_the_error(
    inner: pytest.Pytester,
) -> None:
    inner.makepyfile(SWALLOWED_ATTEMPT)

    result = inner.runpytest_subprocess()

    # The test passes by itself; the guard's fixture then fails it.
    result.assert_outcomes(passed=2, errors=1)
    result.stdout.fnmatch_lines([
        '*refused network use:*',
        f'*connect {OUTSIDE}:80 (1): *test_swallows_the_error*',
    ])


def test_attempt_of_a_wider_fixture_fails_its_first_test(
    inner: pytest.Pytester,
) -> None:
    inner.makepyfile(f'''
        import socket

        import pytest


        @pytest.fixture(scope='module')
        def answer():
            try:
                return socket.getaddrinfo('{NO_SUCH_NAME}', 80)
            except OSError:
                return None


        def test_first(answer):
            pass


        def test_second(answer):
            pass
    ''')

    result = inner.runpytest_subprocess()

    result.assert_outcomes(passed=2, errors=1)
    result.stdout.fnmatch_lines([f'*lookup {NO_SUCH_NAME} (1): *'])
    result.stdout.fnmatch_lines(['*ERROR at teardown of test_first*'])


def test_network_marker_turns_the_guard_off(inner: pytest.Pytester) -> None:
    inner.makepyfile(f'''
        import socket

        import pytest

        from tests.support import netguard


        @pytest.fixture
        def stand_in(monkeypatch):
            # In place of the real lookup: nothing leaves the machine.
            monkeypatch.setitem(
                netguard.ORIGINALS, 'getaddrinfo',
                lambda host, *rest, **more: 'looked up ' + host)


        @pytest.mark.network
        def test_marked(stand_in):
            answer = socket.getaddrinfo('{NO_SUCH_NAME}', 80)
            assert answer == 'looked up {NO_SUCH_NAME}'


        def test_not_marked(stand_in):
            with pytest.raises(OSError):
                socket.getaddrinfo('{NO_SUCH_NAME}', 80)
    ''')

    result = inner.runpytest_subprocess('-m', 'network or not network')

    # The marked test reaches the stand-in. The other one is refused,
    # passes its own assertion, and is failed by the guard.
    result.assert_outcomes(passed=2, errors=1)
    result.stdout.fnmatch_lines(['*ERROR at teardown of test_not_marked*'])


MARKED_AND_NOT = '''
    import pytest


    @pytest.mark.network
    def test_marked():
        pass


    def test_not_marked():
        pass
'''


def test_marked_tests_are_skipped_unless_asked_for(
    inner: pytest.Pytester,
) -> None:
    # The inner project has no addopts: a bare `pytest` in the repo
    # root does not read tests/pytest.ini either.
    inner.makepyfile(MARKED_AND_NOT)

    result = inner.runpytest_subprocess('-rs')

    result.assert_outcomes(passed=1, skipped=1)
    result.stdout.fnmatch_lines(['*ask for it with -m network*'])


@pytest.mark.parametrize('expression,outcomes', [
    ('network', {'passed': 1, 'deselected': 1}),
    ('not network', {'passed': 1, 'deselected': 1}),
    ('network or not network', {'passed': 2}),
])
def test_marker_expression_decides_about_marked_tests(
    inner: pytest.Pytester, expression: str, outcomes: dict[str, int]
) -> None:
    inner.makepyfile(MARKED_AND_NOT)

    result = inner.runpytest_subprocess('-m', expression)

    result.assert_outcomes(**outcomes)


def test_record_mode_lists_attempts_and_fails_no_test(
    inner: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv('SUOMISF_NETGUARD', 'record')
    inner.makepyfile(SWALLOWED_ATTEMPT)

    result = inner.runpytest_subprocess()

    result.assert_outcomes(passed=2)
    result.stdout.fnmatch_lines([
        '*network attempts (refused)*',
        f'*connect {OUTSIDE}:80 (1): *test_swallows_the_error*',
    ])


def test_addopts_leave_network_tests_out() -> None:
    config = configparser.ConfigParser()
    config.read(ROOT / 'tests' / 'pytest.ini', encoding='utf-8')

    # With this a plain `pytest` skips them; `pytest -m network` on
    # the command line comes later and wins.
    assert '-m "not network"' in config['pytest']['addopts']
    assert 'network:' in config['pytest']['markers']


def _module(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> types.ModuleType:
    """An importable module with `fetch` bound, as a route module
    binds what it imports."""
    module = types.ModuleType(name)
    module.fetch = 'the real one'  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, name, module)
    return module


def test_patch_in_route_modules_sets_every_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flask_copy = _module(monkeypatch, 'app.api_zzstub')
    fastapi_copy = _module(monkeypatch, 'app.web.routers.zzstub')

    with monkeypatch.context() as patch:
        patch_in_route_modules(patch, 'zzstub', 'fetch', 'a stub')
        assert flask_copy.fetch == 'a stub'
        assert fastapi_copy.fetch == 'a stub'

    assert flask_copy.fetch == 'the real one'
    assert fastapi_copy.fetch == 'the real one'


def test_patch_in_route_modules_with_one_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flask_copy = _module(monkeypatch, 'app.api_zzstub')

    patch_in_route_modules(monkeypatch, 'zzstub', 'fetch', 'a stub')

    assert flask_copy.fetch == 'a stub'


def test_patch_in_route_modules_refuses_what_is_not_there(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _module(monkeypatch, 'app.api_zzstub')

    # A stub that lands nowhere would let the real call through.
    with pytest.raises(LookupError, match='zznone'):
        patch_in_route_modules(monkeypatch, 'zznone', 'fetch', 'a stub')
    with pytest.raises(AttributeError):
        patch_in_route_modules(monkeypatch, 'zzstub', 'no_such', 'a stub')
