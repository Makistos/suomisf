"""API endpoints for Palaute, messages to the admins.

Design: suomisf-ui docs/ui-redesign/pages/feedback.md.
"""

from flask import Response, request

from app import app
from app.api_helpers import make_api_response
from app.api_jwt import jwt_admin_required, optional_user_id
from flask_jwt_extended import (
    get_jwt,
    get_jwt_identity,
    jwt_required,
    verify_jwt_in_request,
)

from app.impl_feedback import (
    feedback_add_entry,
    feedback_counts,
    feedback_create,
    feedback_delete,
    feedback_get,
    feedback_image_upload,
    feedback_list,
    feedback_mine,
    feedback_mine_one,
    feedback_remove_personal_data,
    feedback_update,
)
from app.impl import ResponseType


def client_ip() -> str:
    """The sender's address: nginx's X-Real-IP ($remote_addr), else the
    socket's. X-Forwarded-For is client-controlled and not used (S2)."""
    return (
        request.headers.get('X-Real-IP') or request.remote_addr or ''
    ).strip()


@app.route('/api/feedback', methods=['post'])
def api_feedback_create() -> Response:
    """
    Send a message to the admins. Anyone can send (S1: limits and a bot trap).

    URL: POST /api/feedback

    Authentication: optional; a signed-in sender continues the conversation
    in the site.

    Body (JSON): kind ("data" | "bug" | "other"), text (10-5000 characters),
    email?, page_kind?, page_id?, page_title?, page_url? (a site path),
    website (the bot trap; must be empty).

    Response 201: {"id": int, "upload_token": str | null} (a token only for a
    visitor, valid 10 minutes for 3 pictures). 400 with a Finnish reason;
    429 when the sender has sent too many messages.
    """
    data = request.get_json(silent=True)
    return make_api_response(
        feedback_create(data, optional_user_id(), client_ip())
    )


MAX_IMAGE_REQUEST = 6 * 1024 * 1024


def _is_admin() -> bool:
    """ Whether the caller has a valid admin token (no token: False). """
    try:
        verify_jwt_in_request(optional=True)
        return bool(get_jwt().get('is_administrator'))
    except Exception:  # pylint: disable=broad-exception-caught
        return False


@app.route('/api/feedback/<int:feedbackid>/images', methods=['post'])
def api_feedback_image_upload(feedbackid: int) -> Response:
    """
    Add a picture to a message (one per request; at most 3 per entry).

    URL: POST /api/feedback/<id>/images

    Authentication: the signed-in sender or an admin (JWT), or a visitor
    with the message's X-Upload-Token (10 minutes, S7).

    Body (multipart): file; entry_id? (default: the uploader's newest
    entry).

    Response 201: {"id": int, "image_src": str}. 400 "Kuva ei kelpaa." or
    "Enintään 3 kuvaa."; 403 without the right; 413 over 6 MB.
    """
    if (request.content_length or 0) > MAX_IMAGE_REQUEST:
        return make_api_response(ResponseType('Kuva on liian suuri.', 413))
    file = request.files.get('file')
    if file is None:
        return make_api_response(ResponseType('Kuva puuttuu.', 400))
    entry = request.form.get('entry_id')
    entry_id = int(entry) if entry and entry.isdigit() else None
    return make_api_response(
        feedback_image_upload(
            feedbackid,
            entry_id,
            file,
            optional_user_id(),
            request.headers.get('X-Upload-Token'),
            _is_admin(),
        )
    )


def _me() -> int:
    return int(get_jwt_identity())


@app.route('/api/feedback/mine', methods=['get'])
@jwt_required()  # type: ignore
def api_feedback_mine() -> Response:
    """
    The signed-in user's messages, newest activity first.

    URL: GET /api/feedback/mine (login). Response 200: [{id, kind, status,
    page_title, page_url, created, last_activity, first_line,
    unseen_replies}].
    """
    return make_api_response(feedback_mine(_me()))


@app.route('/api/feedback/mine/<int:feedbackid>', methods=['get'])
@jwt_required()  # type: ignore
def api_feedback_mine_one(feedbackid: int) -> Response:
    """
    One of the user's own messages with its conversation; marks the admins'
    replies seen. Someone else's message: 404.

    URL: GET /api/feedback/mine/<id> (login).
    """
    return make_api_response(feedback_mine_one(_me(), feedbackid))


@app.route('/api/feedback/<int:feedbackid>/entries', methods=['post'])
@jwt_required()  # type: ignore
def api_feedback_add_entry(feedbackid: int) -> Response:
    """
    A reply in the site: the signed-in sender's (status -> unread) or an
    admin's to a signed-in sender (status -> replied).

    URL: POST /api/feedback/<id>/entries (login). Body: {"text": str}.
    Response 201: {"id": int}; 400 for a visitor's message ("Vierailijalle
    vastataan sähköpostilla."); 404 for someone else's.
    """
    return make_api_response(
        feedback_add_entry(feedbackid, request.get_json(silent=True), _me(),
                           _is_admin()))


@app.route('/api/feedback/counts', methods=['get'])
@jwt_required()  # type: ignore
def api_feedback_counts() -> Response:
    """
    URL: GET /api/feedback/counts (login). Response 200: {unseen_replies};
    for admins also {unread, by_status: {unread, read, replied, done}}.
    """
    return make_api_response(feedback_counts(_me(), _is_admin()))


@app.route('/api/feedback', methods=['get'])
@jwt_admin_required()  # type: ignore
def api_feedback_list() -> Response:
    """
    The admin list, newest first, 50 a page.

    URL: GET /api/feedback?status=open|unread|read|replied|done|all
    &kind=data|bug|other&page=1 (admin). Response 200: {total, page, rows:
    [{id, kind, status, created, page_title, first_line, sender: {user:
    {id, name} | null, has_email}}], counts: {open, unread, read, replied,
    done, all}}.
    """
    return make_api_response(feedback_list(request.args.to_dict()))


@app.route('/api/feedback/<int:feedbackid>', methods=['get'])
@jwt_admin_required()  # type: ignore
def api_feedback_get(feedbackid: int) -> Response:
    """
    Everything about a message (admin); an unread message becomes read.

    URL: GET /api/feedback/<id> (admin).
    """
    return make_api_response(feedback_get(feedbackid, _me()))


@app.route('/api/feedback/<int:feedbackid>', methods=['put'])
@jwt_admin_required()  # type: ignore
def api_feedback_update(feedbackid: int) -> Response:
    """
    Set the status or save the admins' discussion (sanitised HTML).

    URL: PUT /api/feedback/<id> (admin). Body: {"status": ...} or
    {"admin_notes": html}. 400 "Ei sähköpostia, johon vastata." for
    replied without a way to answer.
    """
    return make_api_response(
        feedback_update(feedbackid, request.get_json(silent=True), _me()))


@app.route('/api/feedback/<int:feedbackid>/remove-personal-data',
           methods=['post'])
@jwt_admin_required()  # type: ignore
def api_feedback_remove_personal_data(feedbackid: int) -> Response:
    """
    Remove the email, IP hash and pictures (files too); keep the rest.

    URL: POST /api/feedback/<id>/remove-personal-data (admin).
    """
    return make_api_response(
        feedback_remove_personal_data(feedbackid, _me()))


@app.route('/api/feedback/<int:feedbackid>', methods=['delete'])
@jwt_admin_required()  # type: ignore
def api_feedback_delete(feedbackid: int) -> Response:
    """
    Delete a message with its conversation and picture files.

    URL: DELETE /api/feedback/<id> (admin).
    """
    return make_api_response(feedback_delete(feedbackid))
