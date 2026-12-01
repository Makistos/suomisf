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

import bleach
from flask import request
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from app import app
from app.impl import ResponseType
from app.discord import (
    feedback_discord_followup,
    feedback_discord_new,
    post_to_discord,
)
from app.feedback_images import delete_feedback_image, store_feedback_image
from app.orm_decl import Feedback, FeedbackEntry, FeedbackImage, User
from app.route_helpers import new_session
from app.thumbnails import thumb_src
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
    protocol-relative "//", backslash or control character or space
    anywhere (browsers drop tab/CR/LF, so "/\t/evil" would become
    "//evil", S10)."""
    if not isinstance(url, str):
        return None
    url = url.strip()
    if (
        not url.startswith('/')
        or url.startswith('//')
        or '\\' in url
        or any(ord(c) < 0x21 or ord(c) == 0x7F for c in url)
        or len(url) > 500
    ):
        return None
    return url


def valid_email(email: str) -> bool:
    """One address, no spaces or line breaks, at most 254 characters (S11)."""
    return len(email) <= 254 and _EMAIL.match(email) is not None


def _limit(period: str) -> int:
    default = LIMIT_HOUR if period == 'HOUR' else LIMIT_DAY
    return int(app.config.get(f'FEEDBACK_LIMIT_{period}', default))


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
    return in_hour >= _limit('HOUR') or len(recent) >= _limit('DAY')



def _user_over_limit(session: Any, user_id: int) -> bool:
    """ A signed-in sender's own entries (first messages and replies)
    under the same limit as sending: 5 an hour, 20 a day (S1). """
    now = datetime.datetime.now()
    recent = session.query(FeedbackEntry.created).filter(
        FeedbackEntry.author_user_id == user_id,
        FeedbackEntry.from_admin.is_(False),
        FeedbackEntry.created > now - datetime.timedelta(days=1)).all()
    hour_ago = now - datetime.timedelta(hours=1)
    in_hour = sum(1 for (created,) in recent if created > hour_ago)
    return in_hour >= _limit('HOUR') or len(recent) >= _limit('DAY')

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
        note = feedback_discord_new(fb, text)
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('feedback_create: %s', exp.__class__.__name__)
        return ResponseType(
            'Viestin tallennus epäonnistui.',
            HttpResponseCode.INTERNAL_SERVER_ERROR.value,
        )
    finally:
        session.close()
    # after saving: Discord being down never loses a message
    post_to_discord(note)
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
    by the uploader (a signed-in user or admin by their account, also an
    admin's own message; a token visitor's message). """
    if entry_id is not None:
        return next((e for e in fb.entries if e.id == entry_id), None)
    for entry in reversed(fb.entries):
        if user_id is not None and entry.author_user_id == user_id:
            return entry
        if user_id is None and not entry.from_admin \
                and entry.author_user_id is None:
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


def _iso(value: Optional[datetime.datetime]) -> Optional[str]:
    return value.isoformat(timespec='seconds') if value else None


def _first_line(fb: Any) -> str:
    text = fb.entries[0].text if fb.entries else ''
    return text.strip().splitlines()[0][:120] if text.strip() else ''


def _unseen(fb: Any) -> int:
    return sum(1 for e in fb.entries if e.from_admin and (
        fb.user_seen_at is None or e.created > fb.user_seen_at))


def _names(session: Any, ids: set) -> Dict[int, str]:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    rows = session.query(User.id, User.name).filter(User.id.in_(ids)).all()
    return dict(rows)


def entry_json(entry: Any, names: Dict[int, str],
               show_own_author: bool) -> Dict[str, Any]:
    """ One conversation entry. An admin's entries name the admin; the
    sender's own entries have author null unless show_own_author. """
    author = None
    if entry.from_admin or show_own_author:
        author = names.get(entry.author_user_id)
    return {
        'id': entry.id,
        'from_admin': entry.from_admin,
        'author': author,
        'text': entry.text,
        'created': _iso(entry.created),
        'images': [{'id': i.id, 'image_src': i.image_src,
                    'thumb_src': thumb_src(i.image_src)}
                   for i in entry.images],
    }


def _page(fb: Any) -> Dict[str, Any]:
    return {'page_kind': fb.page_kind, 'page_id': fb.page_id,
            'page_title': fb.page_title, 'page_url': fb.page_url}


def feedback_mine(user_id: int) -> ResponseType:
    """ The signed-in user's messages, newest activity first; never the
    admins' notes, the email or the IP hash (S8). """
    session = new_session()
    try:
        rows = session.query(Feedback).filter(
            Feedback.user_id == user_id).all()
        out = [{
            'id': fb.id, 'kind': fb.kind, 'status': fb.status,
            'page_title': fb.page_title, 'page_url': fb.page_url,
            'created': _iso(fb.created),
            'last_activity': _iso(max(e.created for e in fb.entries)
                                  if fb.entries else fb.created),
            'first_line': _first_line(fb), 'unseen_replies': _unseen(fb),
        } for fb in rows]
        out.sort(key=lambda r: r['last_activity'] or '', reverse=True)
        return ResponseType(out, HttpResponseCode.OK.value)
    finally:
        session.close()


def feedback_mine_one(user_id: int, feedback_id: int) -> ResponseType:
    """ One of the user's own messages with its conversation; marks the
    admins' replies seen. Someone else's message is 404 (S6). """
    session = new_session()
    try:
        fb = session.query(Feedback).get(feedback_id)
        if fb is None or fb.user_id is None or fb.user_id != user_id:
            return ResponseType('Viestiä ei löydy.',
                                HttpResponseCode.NOT_FOUND.value)
        names = _names(session, {e.author_user_id for e in fb.entries})
        body = {'id': fb.id, 'kind': fb.kind, 'status': fb.status,
                'created': _iso(fb.created), **_page(fb),
                'entries': [entry_json(e, names, False)
                            for e in fb.entries]}
        fb.user_seen_at = datetime.datetime.now()
        session.commit()
        return ResponseType(body, HttpResponseCode.OK.value)
    finally:
        session.close()


def feedback_add_entry(feedback_id: int, data: Any, user_id: int,
                       is_admin: bool) -> ResponseType:
    """ A reply in the site: the sender's (status back to Unread) or an
    admin's to a signed-in sender (Replied). A visitor is answered by
    email outside the site. """
    text, error = _text(data if isinstance(data, dict) else {})
    if error:
        return error
    session = new_session()
    try:
        fb = session.query(Feedback).get(feedback_id)
        is_sender = fb is not None and fb.user_id is not None \
            and fb.user_id == user_id
        if fb is None or not (is_sender or is_admin):
            return ResponseType('Viestiä ei löydy.',
                                HttpResponseCode.NOT_FOUND.value)
        from_admin = is_admin and not is_sender
        if from_admin and fb.user_id is None:
            return _bad('Vierailijalle vastataan sähköpostilla.')
        if not from_admin and _user_over_limit(session, user_id):
            return ResponseType(MSG_TOO_MANY, TOO_MANY)
        entry = FeedbackEntry(text=text, from_admin=from_admin,
                              author_user_id=user_id)
        fb.entries.append(entry)
        now = datetime.datetime.now()
        fb.status = 'replied' if from_admin else 'unread'
        fb.status_by, fb.status_at = user_id, now
        session.commit()
        entry_id = entry.id
    except SQLAlchemyError as exp:
        session.rollback()
        app.logger.error('feedback_add_entry: %s', exp.__class__.__name__)
        return ResponseType('Viestin tallennus epäonnistui.',
                            HttpResponseCode.INTERNAL_SERVER_ERROR.value)
    finally:
        session.close()
    if not from_admin:
        post_to_discord(feedback_discord_followup(feedback_id))
    return ResponseType({'id': entry_id}, HttpResponseCode.CREATED.value)


def feedback_counts(user_id: int, is_admin: bool) -> ResponseType:
    """ The user's unseen admin replies; for admins also the statuses. """
    session = new_session()
    try:
        mine = session.query(Feedback).filter(
            Feedback.user_id == user_id).all()
        body: Dict[str, Any] = {
            'unseen_replies': sum(_unseen(fb) for fb in mine)}
        if is_admin:
            rows = session.query(Feedback.status, func.count(Feedback.id))\
                .group_by(Feedback.status).all()
            by_status = dict.fromkeys(STATUSES, 0)
            by_status.update(dict(rows))
            body['unread'] = by_status['unread']
            body['by_status'] = by_status
        return ResponseType(body, HttpResponseCode.OK.value)
    finally:
        session.close()


PAGE_ROWS = 50
OPEN = ('unread', 'read', 'replied')
NOTE_TAGS = ['p', 'br', 'strong', 'b', 'em', 'i', 'u', 'ul', 'ol', 'li', 'a']
NOTE_ATTRS = {'a': ['href']}
NOTE_PROTOCOLS = ['http', 'https', 'mailto']


def clean_notes(html: str) -> str:
    """ The admins' discussion, limited to the editor's toolbar (S5). """
    return bleach.clean(html or '', tags=NOTE_TAGS, attributes=NOTE_ATTRS,
                        protocols=NOTE_PROTOCOLS, strip=True)


def feedback_list(args: Dict[str, str]) -> ResponseType:
    """ The admin list: status (open | unread | read | replied | done |
    all; default open), kind, page (50 a page), newest first. """
    status = args.get('status') or 'open'
    kind = args.get('kind') or ''
    try:
        page = max(1, int(args.get('page') or 1))
    except ValueError:
        page = 1
    allowed = (*STATUSES, 'open', 'all')
    if status not in allowed or (kind and kind not in KINDS):
        return _bad('Virheellinen rajaus.')
    session = new_session()
    try:
        query = session.query(Feedback)
        if status == 'open':
            query = query.filter(Feedback.status.in_(OPEN))
        elif status != 'all':
            query = query.filter(Feedback.status == status)
        if kind:
            query = query.filter(Feedback.kind == kind)
        total = query.count()
        rows = query.order_by(Feedback.created.desc(), Feedback.id.desc())\
            .offset((page - 1) * PAGE_ROWS).limit(PAGE_ROWS).all()
        names = _names(session, {fb.user_id for fb in rows})
        counted = dict(session.query(Feedback.status, func.count(Feedback.id))
                       .group_by(Feedback.status).all())
        counts = {s: counted.get(s, 0) for s in STATUSES}
        counts['open'] = sum(counts[s] for s in OPEN)
        counts['all'] = sum(counted.values())
        out = [{
            'id': fb.id, 'kind': fb.kind, 'status': fb.status,
            'created': _iso(fb.created), 'page_title': fb.page_title,
            'first_line': _first_line(fb),
            'sender': {
                'user': ({'id': fb.user_id, 'name': names.get(fb.user_id)}
                         if fb.user_id else None),
                'has_email': bool(fb.email)},
        } for fb in rows]
        return ResponseType({'total': total, 'page': page, 'rows': out,
                             'counts': counts}, HttpResponseCode.OK.value)
    finally:
        session.close()


def _not_found() -> ResponseType:
    return ResponseType('Viestiä ei löydy.', HttpResponseCode.NOT_FOUND.value)


def feedback_get(feedback_id: int, admin_id: int) -> ResponseType:
    """ Everything about a message, for admins; Unread becomes Read. """
    session = new_session()
    try:
        fb = session.query(Feedback).get(feedback_id)
        if fb is None:
            return _not_found()
        if fb.status == 'unread':
            fb.status = 'read'
            fb.status_by, fb.status_at = admin_id, datetime.datetime.now()
            session.commit()
        names = _names(session, {
            fb.user_id, fb.admin_notes_by, fb.status_by,
            fb.personal_data_removed_by,
            *(e.author_user_id for e in fb.entries)})
        body = {
            'id': fb.id, 'kind': fb.kind, 'status': fb.status,
            'created': _iso(fb.created), **_page(fb), 'email': fb.email,
            'user': ({'id': fb.user_id, 'name': names.get(fb.user_id)}
                     if fb.user_id else None),
            'entries': [entry_json(e, names, True) for e in fb.entries],
            'admin_notes': fb.admin_notes,
            'admin_notes_by': names.get(fb.admin_notes_by),
            'admin_notes_at': _iso(fb.admin_notes_at),
            'status_by': names.get(fb.status_by),
            'status_at': _iso(fb.status_at),
            'personal_data_removed_at': _iso(fb.personal_data_removed_at),
            'personal_data_removed_by': names.get(fb.personal_data_removed_by),
        }
        return ResponseType(body, HttpResponseCode.OK.value)
    finally:
        session.close()


def feedback_update(feedback_id: int, data: Any,
                    admin_id: int) -> ResponseType:
    """ An admin sets the status or saves the discussion (sanitised). """
    if not isinstance(data, dict) or not (
            'status' in data or 'admin_notes' in data):
        return _bad('Virheellinen pyyntö.')
    session = new_session()
    try:
        fb = session.query(Feedback).get(feedback_id)
        if fb is None:
            return _not_found()
        now = datetime.datetime.now()
        if 'status' in data:
            status = data['status']
            if status not in STATUSES:
                return _bad('Virheellinen tila.')
            if status == 'replied' and fb.user_id is None and not fb.email:
                return _bad('Ei sähköpostia, johon vastata.')
            fb.status, fb.status_by, fb.status_at = status, admin_id, now
        if 'admin_notes' in data:
            notes = data['admin_notes']
            fb.admin_notes = clean_notes(notes if isinstance(notes, str)
                                         else '')
            fb.admin_notes_by, fb.admin_notes_at = admin_id, now
        session.commit()
        return ResponseType({'id': fb.id, 'status': fb.status},
                            HttpResponseCode.OK.value)
    finally:
        session.close()


def _drop_images(fb: Any) -> None:
    for entry in fb.entries:
        for image in list(entry.images):
            delete_feedback_image(image.image_src)
            entry.images.remove(image)


def feedback_remove_personal_data(feedback_id: int,
                                  admin_id: int) -> ResponseType:
    """ Remove the email, the IP hash, the token and the pictures (files
    too); keep the text, page, statuses, discussion and account link. """
    session = new_session()
    try:
        fb = session.query(Feedback).get(feedback_id)
        if fb is None:
            return _not_found()
        _drop_images(fb)
        fb.email = fb.ip_hash = fb.upload_token = None
        fb.upload_token_expires = None
        fb.personal_data_removed_at = datetime.datetime.now()
        fb.personal_data_removed_by = admin_id
        session.commit()
        return ResponseType({'id': fb.id}, HttpResponseCode.OK.value)
    finally:
        session.close()


def feedback_delete(feedback_id: int) -> ResponseType:
    """ Delete a message, its conversation and its picture files. """
    session = new_session()
    try:
        fb = session.query(Feedback).get(feedback_id)
        if fb is None:
            return _not_found()
        _drop_images(fb)
        session.delete(fb)
        session.commit()
        return ResponseType({'id': feedback_id}, HttpResponseCode.OK.value)
    finally:
        session.close()
