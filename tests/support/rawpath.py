"""
Request a path exactly as the server would hand it to the application.

A test client takes a URL, and in a URL two leading slashes name a
host: //static/x would go to a host called "static" as /x. A server
passes such a path on as it came, and the frontend does ask for them
in dev and E2E (its image address ends with a slash and the image
paths begin with one). The same goes for /static/../x, which a client
tidies away before sending.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

if TYPE_CHECKING:
    from werkzeug.test import Client, TestResponse


def get_raw(client: Client, path: str) -> TestResponse:
    """GET the path as it is written, without reading it as a URL."""
    environ = EnvironBuilder(method='GET').get_environ()
    environ['PATH_INFO'] = path
    environ['REQUEST_URI'] = path
    environ['RAW_URI'] = path
    return client.open(Request(environ))
