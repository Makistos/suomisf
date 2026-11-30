"""API endpoints for Palaute, messages to the admins.

Design: suomisf-ui docs/ui-redesign/pages/feedback.md.
"""

from flask import Response, request

from app import app
from app.api_helpers import make_api_response
from app.api_jwt import optional_user_id
from app.impl_feedback import client_ip, feedback_create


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
