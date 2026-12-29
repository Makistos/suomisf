"""
Who is making the request.

The code below the API layer asks here instead of asking the web
framework, so that it does not import Flask and stays as it is when
FastAPI takes the requests
(docs/superpowers/plans/2026-12-28-fastapi-migration.md, Tasks 6 and 9).
"""
from typing import Optional

from flask_jwt_extended import get_jwt_identity


def current_user_id() -> Optional[str]:
    """The id of the user whose token the request was checked with, as
    the token holds it: text. None when there is none: outside a
    request (a script), or when no token was checked."""
    try:
        identity: Optional[str] = get_jwt_identity()
    except RuntimeError:
        # What Flask-JWT-Extended raises in both of those cases.
        return None
    return identity
