"""
When a list was last active, and who is allowed to have claims counted in it.

Uses the same stub database as test_security.py.
"""

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

from main import app
from models.base import get_db
from services.list_activity import last_activity
from tests.test_security import (  # noqa: F401  (fixtures are used by name)
    USER_ID, StubDb, bearer, client, fresh_rate_limits, make_user
)

OWNER, FRIEND = uuid.uuid4(), uuid.uuid4()

def day(month: int) -> datetime:
    return datetime(2026, month, 1, tzinfo=timezone.utc)

def make_list(**overrides):
    fields = dict(id=uuid.uuid4(), user_id=OWNER, created_at=day(1), updated_at=None)
    return SimpleNamespace(**{**fields, **overrides})

def db_with(*rows):
    db = MagicMock()
    db.query.return_value.filter.return_value.group_by.return_value.all.return_value = list(rows)
    return db

def test_the_newest_edit_wins_whether_to_the_list_or_its_items():
    a, b, c = make_list(updated_at=day(5)), make_list(), make_list()
    db = db_with((a.id, day(2), day(3), None), (b.id, day(2), day(6), None), (c.id, day(4), None, None))
    assert last_activity(db, [a, b, c]) == {a.id: day(5), b.id: day(6), c.id: day(4)}
    assert db.query.call_count == 1

def test_an_empty_list_was_last_active_when_it_was_made():
    wishlist = make_list()
    assert last_activity(db_with(), [wishlist]) == {wishlist.id: day(1)}

def test_no_lists_asks_nothing():
    db = MagicMock()
    assert last_activity(db, []) == {}
    db.query.assert_not_called()

def test_a_claim_counts_for_a_friend_but_never_for_the_owner():
    wishlist = make_list()
    db = db_with((wishlist.id, day(2), None, day(9)))
    assert last_activity(db, [wishlist], FRIEND)[wishlist.id] == day(9)
    assert last_activity(db, [wishlist], OWNER)[wishlist.id] == day(2)
    assert last_activity(db, [wishlist])[wishlist.id] == day(2)

# Endpoints ------------------------------------------------------------------

def full_list(user_id):
    return make_list(
        user_id=user_id, title='Kitchen', description=None, color=None, is_public=True, image=None,
        thumbnail_type='icon', thumbnail_icon=None, thumbnail_image=None, use_item_colors=False,
        default_view='list', due_date=None, visibility_mode='blind',
    )

class SequenceDb(StubDb):
    """Answers each .all() in turn."""
    def __init__(self, *answers):
        super().__init__(make_user())
        self.query_chain.join.return_value = self.query_chain
        self.query_chain.all.side_effect = list(answers)

def get(client, path, *answers):
    app.dependency_overrides[get_db] = lambda: SequenceDb(*answers)
    try:
        response = client.get(path, headers=bearer())
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200, response.text
    return response.json()[0]

def month_of(value: str) -> int:
    return datetime.fromisoformat(value.replace('Z', '+00:00')).month

def claimed_row(wishlist):
    return [(wishlist.id, day(2), None, day(9))]

def test_my_lists_do_not_reveal_a_claim(client):
    wishlist = full_list(USER_ID)
    body = get(client, '/wishlists/', [wishlist], [(wishlist.id, 1)], claimed_row(wishlist))
    assert month_of(body['last_activity_at']) == 2

def saved(client, owner_id):
    wishlist = full_list(owner_id)
    owner = SimpleNamespace(id=owner_id, name='Sam', username='sam')
    return get(
        client, '/friends/wishlists',
        [SimpleNamespace(wishlist_id=wishlist.id)], [(wishlist, owner)],
        [(wishlist.id, 1)], claimed_row(wishlist),
    )

def test_a_friends_list_counts_claims(client):
    assert month_of(saved(client, OWNER)['last_activity_at']) == 9

def test_saving_your_own_list_does_not_reveal_a_claim(client):
    assert month_of(saved(client, USER_ID)['last_activity_at']) == 2

def test_a_claimed_item_carries_its_lists_activity(client):
    wishlist = full_list(OWNER)
    item = SimpleNamespace(
        id=uuid.uuid4(), name='Lamp', description=None, price=None, image=None, image_fit='contain',
        user_id=OWNER, user=SimpleNamespace(name='Sam', username='sam'),
        wishlist_id=wishlist.id, wishlist=wishlist, claimed_at=day(3),
    )
    body = get(client, '/wishlist/claimed/my-items', [item], claimed_row(wishlist))
    assert month_of(body['wishlist_last_activity_at']) == 9
