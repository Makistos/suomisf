"""
Stubs for calls that leave the machine, usable whichever framework
serves the route.

A call is stubbed where it is made, in the impl module
(`monkeypatch.setattr(pricing.requests, 'get', fake)`).
`replay_recorded_pages` does that for the price scrapers and the
award importers, with the pages recorded in tests/fixtures/html.

The exception is a name that a route module binds when it is imported,
such as `from .impl_wikimedia import find_person_images`: a stub in the
impl module comes too late for it, and a stub in the Flask module alone
stops working the day the route is ported. `patch_in_route_modules`
sets it in every copy of the route module.
"""
from __future__ import annotations

import gzip
import importlib
import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import pytest
import requests

RECORDED_PAGES = Path(__file__).resolve().parents[1] / 'fixtures' / 'html'
# The impl modules whose requests.get the recorded pages answer.
REPLAYED_MODULES = ('app.impl_pricing', 'app.impl_award_import')


@dataclass
class RecordedResponse:
    """The parts of requests.Response the scrapers use. Not frozen:
    a scraper sets `encoding` before it reads `text`."""
    content: bytes
    status_code: int
    url: str
    encoding: str = 'utf-8'
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status_code < 400

    @property
    def text(self) -> str:
        return self.content.decode(self.encoding, errors='replace')

    def json(self) -> Any:
        return json.loads(self.content)

    def raise_for_status(self) -> None:
        if not self.ok:
            raise requests.HTTPError(f'{self.status_code} for {self.url}')


@lru_cache(maxsize=1)
def recorded_index() -> dict[str, Any]:
    """index.json of tests/fixtures/html: `pages` by request key, and
    the `query` and `product_urls` the recording was made with."""
    with (RECORDED_PAGES / 'index.json').open(encoding='utf-8') as file:
        index: dict[str, Any] = json.load(file)
    return index


def _as_text(value: object) -> str:
    return value.decode('latin-1') if isinstance(value, bytes) else str(value)


def recorded_key(url: str, params: Mapping[str, Any] | None = None) -> str:
    """The name of a request in the index, as key_of() of
    tests/scripts/record_scraper_pages.py writes it."""
    if not params:
        return url
    return url + '?' + json.dumps(
        params, sort_keys=True, ensure_ascii=False, default=_as_text)


def recorded_response(
    entry: Mapping[str, Any], content: bytes | None = None
) -> RecordedResponse:
    """The answer recorded under an index entry; `content` replaces
    the bytes of its page."""
    if content is None:
        with gzip.open(RECORDED_PAGES / entry['file']) as file:
            content = file.read()
    return RecordedResponse(
        content=content,
        status_code=entry['status'],
        url=entry['url'],
        encoding=entry.get('encoding') or 'utf-8',
        headers={'Content-Type': entry.get('content_type', '')},
    )


def replay_recorded_pages(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    """Make requests.get of the scraping impl modules answer from
    tests/fixtures/html. A request that was not recorded fails the
    test instead of leaving the machine. The dict that comes back
    maps a URL to bytes that replace its recorded page."""
    overrides: dict[str, bytes] = {}

    def fake_get(
        url: str,
        *args: Any,
        params: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> RecordedResponse:
        key = recorded_key(url, params)
        entry = recorded_index()['pages'].get(key)
        if entry is None:
            raise AssertionError(f'no recorded page for {key}')
        return recorded_response(entry, overrides.get(url))

    # Imported here: loading this module must not load the app.
    for dotted in REPLAYED_MODULES:
        module = importlib.import_module(dotted)
        monkeypatch.setattr(module.requests, 'get', fake_get)
    return overrides


def patch_in_route_modules(
    monkeypatch: pytest.MonkeyPatch, module: str, name: str, value: object
) -> None:
    """Set `name` in app.api_<module> and in app.web.routers.<module>,
    whichever of the two exist."""
    found = False
    for dotted in (f'app.api_{module}', f'app.web.routers.{module}'):
        try:
            target = importlib.import_module(dotted)
        except ModuleNotFoundError as error:
            # Only "this copy does not exist"; a module that exists
            # and fails to import something else is a real error.
            missing = error.name or ''
            if dotted != missing and not dotted.startswith(missing + '.'):
                raise
            continue
        monkeypatch.setattr(target, name, value)
        found = True
    if not found:
        raise LookupError(f'no route module is called {module!r}')
