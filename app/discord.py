""" Discord notes for Palaute (S9).

The webhook address lives only in .env (DISCORD_FEEDBACK_WEBHOOK); empty
means off. A note never carries the sender's email, IP, account or
pictures; mentions are disabled and the message excerpt is escaped, so a
message can't ping the channel or hide a link. A failure is logged and the
message stays saved.
"""
import re
from typing import Any

import requests

from app import app

TIMEOUT = 5
EXCERPT = 200
KIND_LABELS = {'data': 'Virhe tai puute tiedoissa',
               'bug': 'Bugi sivustossa', 'other': 'Muu palaute'}
_MARKDOWN = re.compile(r'([\\*_~|>\[\]()#`-])')


def escape_markdown(text: str) -> str:
    """ Backslash before Markdown's special characters. """
    return _MARKDOWN.sub(r'\\\1', text)


def _one_line(text: str) -> str:
    return ' '.join(text.split())


def post_to_discord(content: str) -> bool:
    """ Post to the feedback webhook; False when off or failed. """
    url = app.config.get('DISCORD_FEEDBACK_WEBHOOK') or ''
    if not url:
        return False
    try:
        resp = requests.post(
            url,
            json={'content': content[:2000],
                  'allowed_mentions': {'parse': []}},
            timeout=TIMEOUT)
        return bool(resp.ok)
    except requests.RequestException as exp:
        # never log the webhook address: it is the secret
        app.logger.warning('discord: post failed (%s)',
                           exp.__class__.__name__)
        return False


def _admin_link(feedback_id: int) -> str:
    base = (app.config.get('FRONTEND_URL') or '').rstrip('/')
    return f'{base}/admin?tyokalu=palaute&viesti={feedback_id}'


def feedback_discord_new(feedback: Any, text: str) -> str:
    """ The note for a new message. """
    sender = 'kirjautunut käyttäjä' if feedback.user_id else 'vieras'
    lines = [f'**Uusi palaute #{feedback.id}**: '
             f'{KIND_LABELS.get(feedback.kind, feedback.kind)} ({sender})']
    if feedback.page_title or feedback.page_url:
        # one line each, escaped; the address as inline code, so no part of
        # it can become a masked link (S9)
        title = escape_markdown(_one_line(feedback.page_title or ''))
        url = _one_line(feedback.page_url or '').replace('`', '')
        lines.append(f'Sivu: {title} `{url}`' if url else f'Sivu: {title}')
    excerpt = escape_markdown(text[:EXCERPT].replace('\n', ' '))
    lines.append(f'> {excerpt}')
    lines.append(_admin_link(feedback.id))
    return '\n'.join(lines)


def feedback_discord_followup(feedback_id: int) -> str:
    """ The note for a signed-in sender's follow-up. """
    return f'Uusi vastaus viestiin #{feedback_id}: {_admin_link(feedback_id)}'
