"""Palaute: messages to the admins.

Anyone can send a message; signed-in senders and admins continue the
conversation in the site. Design: suomisf-ui
docs/ui-redesign/pages/feedback.md; security notes S1-S13 in the
implementation plan docs/ui-redesign/implementation/2026-11-30-feedback.md.

Never log a message's text or email (S8).
"""

import datetime
import hashlib
import re
import secrets
from typing import Any, Dict, Optional

from flask import request
from sqlalchemy.exc import SQLAlchemyError

from app import app
from app.impl import ResponseType
from app.orm_decl import Feedback, FeedbackEntry
from app.route_helpers import new_session
from app.types import HttpResponseCode

KINDS = ('data', 'bug', 'other')
STATUSES = ('unread', 'read', 'replied', 'done')
TEXT_MIN = 10
TEXT_MAX = 5000
LIMIT_HOUR = 5
LIMIT_DAY = 20
TOKEN_MINUTES = 10
TOO_MANY = 429
MSG_TOO_MANY = (
    'Olet lähettänyt monta viestiä lyhyessä ajassa. Yritä myöhemmin uudelleen.'
)
_EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _bad(msg: str) -> ResponseType:
    return ResponseType(msg, HttpResponseCode.BAD_REQUEST.value)


def client_ip() -> str:
    """The sender's address: nginx's X-Real-IP ($remote_addr), else the
    socket's. X-Forwarded-For is client-controlled and not used (S2)."""
    return (
        request.headers.get('X-Real-IP') or request.remote_addr or ''
    ).strip()


def ip_hash(ip: str) -> str:
    """The address as stored: only for the send limit (S8)."""
    secret = app.config.get('SECRET_KEY') or ''
    return hashlib.sha256((secret + ip).encode('utf-8')).hexdigest()


def token_hash(token: str) -> str:
    """A visitor's upload token as stored (S7)."""
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def clean_page_url(url: Any) -> Optional[str]:
    """A site path ("/works/1?x=2") or None: no scheme, host,
    protocol-relative "//" or backslash (S10)."""
    if not isinstance(url, str):
        return None
    url = url.strip()
    if (
        not url.startswith('/')
        or url.startswith('//')
        or '\\' in url
        or len(url) > 500
    ):
        return None
    return url


def valid_email(email: str) -> bool:
    """One address, no spaces or line breaks, at most 254 characters (S11)."""
    return len(email) <= 254 and _EMAIL.match(email) is not None


def _over_limit(session: Any, hashed: str) -> bool:
    now = datetime.datetime.now()
    recent = (
        session.query(Feedback.created)
        .filter(
            Feedback.ip_hash == hashed,
            Feedback.created > now - datetime.timedelta(days=1),
        )
        .all()
    )
    hour_ago = now - datetime.timedelta(hours=1)
    in_hour = sum(1 for (created,) in recent if created > hour_ago)
    return in_hour >= LIMIT_HOUR or len(recent) >= LIMIT_DAY


def _text(
    data: Dict[str, Any],
) -> tuple[Optional[str], Optional[ResponseType]]:
    text = data.get('text')
    text = text.strip() if isinstance(text, str) else ''
    if len(text) < TEXT_MIN:
        return None, _bad('Viesti on liian lyhyt.')
    if len(text) > TEXT_MAX:
        return None, _bad('Viesti on liian pitkä.')
    return text, None


def feedback_create(
    data: Dict[str, Any], user_id: Optional[int], ip: str
) -> ResponseType:
    """Save a new message (Unread). A visitor gets a one-time token for
    adding pictures; a filled bot-trap field is answered as usual and
    nothing is saved (S1)."""
    if not isinstance(data, dict):
        return _bad('Virheellinen pyyntö.')
    if data.get('website'):
        return ResponseType(
            {'id': 0, 'upload_token': None}, HttpResponseCode.CREATED.value
        )
    kind = data.get('kind')
    if kind not in KINDS:
        return _bad('Valitse aihe.')
    text, error = _text(data)
    if error:
        return error
    email = data.get('email')
    email = email.strip() if isinstance(email, str) else ''
    if email and not valid_email(email):
        return _bad('Sähköpostiosoite ei kelpaa.')
    page_id = data.get('page_id')
    page_kind = data.get('page_kind')
    page_title = data.get('page_title')
    hashed = ip_hash(ip)
    token = None if user_id else secrets.token_urlsafe(32)

    session = new_session()
    try:
        if _over_limit(session, hashed):
            return ResponseType(MSG_TOO_MANY, TOO_MANY)
        fb = Feedback(
            kind=kind,
            status='unread',
            user_id=user_id,
            email=email or None,
            ip_hash=hashed,
            page_kind=page_kind[:20]
            if isinstance(page_kind, str) and page_kind
            else None,
            page_id=page_id if isinstance(page_id, int) else None,
            page_title=page_title.strip()[:300]
            if isinstance(page_title, str) and page_title.strip()
            else None,
            page_url=clean_page_url(data.get('page_url')),
            upload_token=token_hash(token) if token else None,
            upload_token_expires=(
                datetime.datetime.now()
                + datetime.timedelta(minutes=TOKEN_MINUTES)
            )
            if token
            else None,
        )
        fb.entries.append(
            FeedbackEntry(text=text, from_admin=False, author_user_id=user_id)
        )
        session.add(fb)
        session.commit()
        fid = fb.id
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('feedback_create: %s', exp.__class__.__name__)
        return ResponseType(
            'Viestin tallennus epäonnistui.',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value,
        )
    finally:
        session.close()
    return ResponseType(
        {'id': fid, 'upload_token': token}, HttpResponseCode.CREATED.value
    )
