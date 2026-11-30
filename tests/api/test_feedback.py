"""
Palaute: messages to the admins (suomisf-ui docs/ui-redesign/pages/feedback.md,
implementation plan docs/ui-redesign/implementation/2026-11-30-feedback.md).

Every row these tests create is deleted afterwards (see `_clean`). Visitor
addresses come from 203.0.113.0/24 (reserved for documentation).
"""
import pytest

from app.orm_decl import Feedback, FeedbackEntry, FeedbackImage, User
from app.route_helpers import new_session


def _clean():
    session = new_session()
    try:
        session.query(Feedback).delete()
        session.query(User).filter(User.name.like('feedback-test-%')).delete(
            synchronize_session=False)
        session.commit()
    finally:
        session.close()


@pytest.fixture(autouse=True)
def clean():
    _clean()
    yield
    _clean()


def test_tables_exist():
    session = new_session()
    try:
        fb = Feedback(kind='data', status='unread')
        entry = FeedbackEntry(text='Kansi on väärä.', from_admin=False)
        entry.images.append(FeedbackImage(image_src='/static/images/feedback/x.jpg'))
        fb.entries.append(entry)
        session.add(fb)
        session.commit()
        fid = fb.id
    finally:
        session.close()
    session = new_session()
    try:
        fb = session.query(Feedback).get(fid)
        assert fb.kind == 'data' and fb.status == 'unread'
        assert [e.text for e in fb.entries] == ['Kansi on väärä.']
        assert fb.entries[0].images[0].image_src.endswith('x.jpg')
    finally:
        session.close()


def test_deleting_a_user_keeps_their_messages():
    session = new_session()
    try:
        user = User(name='feedback-test-user')
        session.add(user)
        session.commit()
        fb = Feedback(kind='other', status='unread', user_id=user.id)
        fb.entries.append(FeedbackEntry(text='Hei!', from_admin=False, author_user_id=user.id))
        session.add(fb)
        session.commit()
        fid = fb.id
        session.delete(user)
        session.commit()
    finally:
        session.close()
    session = new_session()
    try:
        fb = session.query(Feedback).get(fid)
        assert fb is not None
        assert fb.user_id is None
        assert fb.entries[0].author_user_id is None
    finally:
        session.close()
