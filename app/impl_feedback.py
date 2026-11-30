"""Palaute: messages to the admins.

Anyone can send a message; signed-in senders and admins continue the
conversation in the site. Design: suomisf-ui
docs/ui-redesign/pages/feedback.md; security notes S1-S13 in the
implementation plan docs/ui-redesign/implementation/2026-11-30-feedback.md.

Never log a message's text or email (S8).
"""

import datetime
import hashlib
import hmac
import re
import secrets
from typing import Any, Dict, Optional

from flask import request
from sqlalchemy.exc import SQLAlchemyError

from app import app
from app.impl import ResponseType
from app.feedback_images import store_feedback_image
from app.orm_decl import Feedback, FeedbackEntry, FeedbackImage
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


MAX_IMAGES = 3


def _may_add_images(fb: Any, user_id: Optional[int], token: Optional[str],
                    is_admin: bool) -> bool:
    """ An admin, the signed-in sender, or a visitor with the message's
    unexpired upload token (S6, S7). """
    if is_admin:
        return True
    if user_id is not None and fb.user_id == user_id:
        return True
    if not token or not fb.upload_token or fb.upload_token_expires is None:
        return False
    if fb.upload_token_expires < datetime.datetime.now():
        return False
    return hmac.compare_digest(token_hash(token), fb.upload_token)


def _target_entry(fb: Any, entry_id: Optional[int], user_id: Optional[int],
                  is_admin: bool) -> Optional[Any]:
    """ The entry the picture belongs to: the one named, else the newest
    by the uploader (an admin's newest reply; a visitor's first message). """
    if entry_id is not None:
        return next((e for e in fb.entries if e.id == entry_id), None)
    for entry in reversed(fb.entries):
        if is_admin and entry.from_admin:
            return entry
        if not is_admin and not entry.from_admin and (
                user_id is None or entry.author_user_id == user_id):
            return entry
    return None


def feedback_image_upload(feedback_id: int, entry_id: Optional[int],
                          file: Any, user_id: Optional[int],
                          token: Optional[str],
                          is_admin: bool) -> ResponseType:
    """ Add one picture to a message's entry (at most MAX_IMAGES each). """
    session = new_session()
    try:
        fb = session.query(Feedback).get(feedback_id)
        if fb is None or not _may_add_images(fb, user_id, token, is_admin):
            return ResponseType('Ei oikeutta.',
                                HttpResponseCode.FORBIDDEN.value)
        entry = _target_entry(fb, entry_id, user_id, is_admin)
        if entry is None:
            return _bad('Viestiä ei löydy.')
        if len(entry.images) >= MAX_IMAGES:
            return _bad('Enintään 3 kuvaa.')
        try:
            image_src = store_feedback_image(file.read())
        except ValueError as exp:
            return _bad(str(exp))
        image = FeedbackImage(image_src=image_src)
        entry.images.append(image)
        session.commit()
        return ResponseType({'id': image.id, 'image_src': image_src},
                            HttpResponseCode.CREATED.value)
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('feedback_image_upload: %s',
                         exp.__class__.__name__)
        return ResponseType('Kuvan tallennus epäonnistui.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    finally:
        session.close()
