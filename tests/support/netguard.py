"""
No network in tests.

The default suite must not reach anything but this machine. This is a
pytest plugin (tests/conftest.py loads it) that puts a guard in front
of socket.socket.connect, connect_ex and socket.getaddrinfo for the
whole session. Loopback addresses, "localhost" and unix sockets pass:
servers that tests start themselves. (The database driver opens its
connections below Python's socket module and is not affected.)
Anything else is recorded and refused with an OSError. Handlers catch
exceptions, so refusing alone would not show: the test during which it
happened fails as well.

A test marked `network` runs with the guard off, and only when asked
for: `pytest -m network`. Otherwise it is left out, by `-m "not
network"` in tests/pytest.ini, and skipped here when pytest reads
another config file (a bare `pytest` in the repo root does).

SUOMISF_NETGUARD=record refuses and records but fails no test for it,
and lists what was tried at the end of the run.
"""
from __future__ import annotations

import errno
import ipaddress
import os
import socket
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest

RECORD_ONLY = os.environ.get('SUOMISF_NETGUARD') == 'record'


class NetworkRefused(OSError):
    """Raised by the guard in place of reaching the network."""


@dataclass(frozen=True)
class Attempt:
    """One refused use of the network."""
    what: str
    target: str
    test: str


def is_local(host: object) -> bool:
    """Whether a host name or address means this machine's loopback."""
    if isinstance(host, bytes):
        host = host.decode('ascii', 'replace')
    if not isinstance(host, str):
        return False
    if host.lower() == 'localhost':
        return True
    address = _ip_address(host)
    if address is None:
        return False
    mapped = getattr(address, 'ipv4_mapped', None)
    return (mapped or address).is_loopback


def _ip_address(
    host: str,
) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """The address a text spells out, None for a name."""
    try:
        # "fe80::1%eth0": the part after % names an interface.
        return ipaddress.ip_address(host.split('%')[0])
    except ValueError:
        return None


@dataclass
class NetGuard:
    """Decides what may pass and remembers what did not."""
    attempts: list[Attempt] = field(default_factory=list)
    # False while a test marked `network` runs.
    active: bool = True
    current_test: str = ''
    # How many of the attempts some test has already answered for.
    reported: int = 0

    def check_connect(self, family: int, address: object) -> None:
        """Refuse a connection to another machine."""
        if not self.active:
            return
        if family not in (socket.AF_INET, socket.AF_INET6):
            return
        host = address[0] if isinstance(address, tuple) else address
        if is_local(host):
            return
        port = address[1] if isinstance(address, tuple) else ''
        self._refuse('connect', f'{host}:{port}')

    def check_lookup(self, host: object) -> None:
        """Refuse to ask a name server."""
        if not self.active:
            return
        if host in (None, '', b''):
            return
        if isinstance(host, bytes):
            host = host.decode('ascii', 'replace')
        # An address written out needs no name server; connecting to
        # it is judged when it happens.
        if is_local(host) or _ip_address(str(host)) is not None:
            return
        self._refuse('lookup', str(host))

    def unreported(self) -> list[Attempt]:
        """The attempts no test has answered for yet; they count as
        answered from now on."""
        made = self.attempts[self.reported:]
        self.reported = len(self.attempts)
        return made

    def _refuse(self, what: str, target: str) -> None:
        self.attempts.append(Attempt(what, target, self.current_test))
        raise NetworkRefused(
            errno.ENETUNREACH,
            f'tests may not use the network ({what} {target}); stub the '
            'call, or mark the test `network`',
        )


GUARD = NetGuard()
# The real functions, by name. Looked up at each call, so a test of
# the guard can put its own in their place.
ORIGINALS: dict[str, Any] = {}


def install(guard: NetGuard) -> None:
    """Put the guard in front of the socket functions, once."""
    if ORIGINALS:
        return
    ORIGINALS.update(
        connect=socket.socket.connect,
        connect_ex=socket.socket.connect_ex,
        getaddrinfo=socket.getaddrinfo,
    )

    def connect(self: socket.socket, address: Any) -> Any:
        guard.check_connect(self.family, address)
        return ORIGINALS['connect'](self, address)

    def connect_ex(self: socket.socket, address: Any) -> Any:
        guard.check_connect(self.family, address)
        return ORIGINALS['connect_ex'](self, address)

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        guard.check_lookup(host)
        return ORIGINALS['getaddrinfo'](host, *args, **kwargs)

    socket.socket.connect = connect  # type: ignore[method-assign]
    socket.socket.connect_ex = connect_ex  # type: ignore[method-assign]
    socket.getaddrinfo = getaddrinfo


def describe(attempts: list[Attempt]) -> str:
    """The attempts, one line for each target, with their tests."""
    counted = Counter((item.what, item.target) for item in attempts)
    lines = []
    for (what, target), count in sorted(counted.items()):
        tests = sorted({
            item.test or '(outside a test)' for item in attempts
            if (item.what, item.target) == (what, target)
        })
        lines.append(f'{what} {target} ({count}): ' + ', '.join(tests))
    return '\n'.join(lines)


def pytest_configure(config: pytest.Config) -> None:
    install(GUARD)


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Skip the tests marked `network` unless -m names the marker."""
    if 'network' in (config.option.markexpr or ''):
        # The expression decides: "not network", or the tests asked for.
        return
    skip = pytest.mark.skip(
        reason='uses the network; ask for it with -m network')
    for item in items:
        if item.get_closest_marker('network'):
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def _no_network(request: pytest.FixtureRequest) -> Iterator[None]:
    """Fail the test during which something tried to use the network."""
    GUARD.active = request.node.get_closest_marker('network') is None
    GUARD.current_test = request.node.nodeid
    yield
    GUARD.active = True
    GUARD.current_test = ''
    # Also what a wider fixture tried before this test began.
    made = GUARD.unreported()
    if made and not RECORD_ONLY:
        pytest.fail(
            'refused network use:\n' + describe(made),
            pytrace=False,
        )


def pytest_terminal_summary(
    terminalreporter: pytest.TerminalReporter,
) -> None:
    if RECORD_ONLY:
        terminalreporter.section('network attempts (refused)')
        terminalreporter.write_line(describe(GUARD.attempts) or 'none')
