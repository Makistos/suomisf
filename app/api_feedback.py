"""API endpoints for Palaute, messages to the admins.

Design: suomisf-ui docs/ui-redesign/pages/feedback.md.
"""

from flask import Response, request

from app import app
from app.api_helpers import make_api_response
from app.api_jwt import optional_user_id
from flask_jwt_extended import get_jwt, verify_jwt_in_request

from app.impl_feedback import (
    client_ip,
    feedback_create,
    feedback_image_upload,
)
from app.impl import ResponseType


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
