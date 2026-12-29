"""
Tokens for tests, made without the web framework
(docs/superpowers/plans/2026-12-28-fastapi-migration.md, Task 5).

mint_token() writes with PyJWT what Flask-JWT-Extended writes for the
application today, signed with the application's own key. A test gets
a token the API would not hand out (an expired one, one with other
claims), and gets it the same way whichever stack answers.
tests/test_support_tokens.py holds it to the tokens of /api/login.
"""
from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import jwt

Kind = Literal['access', 'refresh']

ALGORITHM = 'HS256'
# How long the application's tokens last.
LIFETIME: dict[Kind, timedelta] = {
    'access': timedelta(minutes=15),
    'refresh': timedelta(days=30),
}


def _key() -> str:
    # Imported here: importing the app connects to the database.
    from app import jwt_secret_key

    key: str = jwt_secret_key
    return key


def app_claims(name: str, *, admin: bool = False) -> dict[str, Any]:
    """The claims /api/login adds to the tokens of a user."""
    return {
        'is_administrator': admin,
        'role': 'admin' if admin else 'user',
        'name': name,
    }


def mint_token(
    identity: int | str,
    *,
    kind: Kind = 'access',
    expires_delta: timedelta | None = None,
    claims: Mapping[str, Any] | None = None,
) -> str:
    """A signed token for the user whose id is `identity`.

    expires_delta: how long from now the token is good; the
        application's own time for that kind unless given. A negative
        one makes a token that has expired.
    claims: more claims, such as app_claims(); one that names a claim
        written here replaces it.
    """
    now = datetime.now(timezone.utc)
    lifetime = LIFETIME[kind] if expires_delta is None else expires_delta
    payload: dict[str, Any] = {
        'fresh': False,
        'iat': now,
        'jti': str(uuid.uuid4()),
        'type': kind,
        # Always text: a subject that is a number is refused.
        'sub': str(identity),
        'nbf': now,
        'csrf': str(uuid.uuid4()),
        'exp': now + lifetime,
    }
    payload.update(claims or {})
    return jwt.encode(payload, _key(), algorithm=ALGORITHM)
