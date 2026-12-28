"""
tests/support/rawpath.py: the application gets the path as written.
"""
from collections.abc import Callable, Iterable
from typing import Any

import pytest
from werkzeug.test import Client

from tests.support.rawpath import get_raw


def _echo_path(
    environ: dict[str, Any], start_response: Callable[..., Any]
) -> Iterable[bytes]:
    """A WSGI application that answers with the path it was given."""
    start_response('200 OK', [('Content-Type', 'text/plain')])
    return [environ['PATH_INFO'].encode()]


@pytest.mark.parametrize('path', [
    '//static/css/x.css',
    '/static/../x',
    '/api//x',
    '/api/x',
])
def test_get_raw_sends_the_path_as_written(path: str) -> None:
    client = Client(_echo_path)

    assert get_raw(client, path).get_data(as_text=True) == path


def test_a_client_reads_two_leading_slashes_as_a_host() -> None:
    # The reason get_raw exists: "static" becomes the host.
    answer = Client(_echo_path).get('//static/css/x.css')

    assert answer.get_data(as_text=True) == '/css/x.css'
