"""Helpers for comparing API responses with stored snapshots (kept out of
conftest.py, which must not be imported by test modules)."""

from typing import Any


def sort_tag_lists(data: Any) -> Any:
    """A copy of data with every list under a 'tags' key sorted by id."""
    if isinstance(data, dict):
        out = {k: sort_tag_lists(v) for k, v in data.items()}
        tags = out.get('tags')
        if isinstance(tags, list) and all(
                isinstance(t, dict) and 'id' in t for t in tags):
            out['tags'] = sorted(tags, key=lambda t: t['id'])
        return out
    if isinstance(data, list):
        return [sort_tag_lists(v) for v in data]
    return data
