"""
Copying items between lists, and the image fit setting.

Uses the same stub database and mocked bucket as test_security.py.
"""

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from models.item import MAX_ITEMS_PER_COPY
from services import s3_service
from tests.test_security import (  # noqa: F401  (fixtures are used by name)
    USER_ID, StubDb, bearer, client, fresh_rate_limits, make_user, s3, use_db
)
from main import app
from models.base import get_db

BUCKET = 'https://test-bucket.s3.amazonaws.com/'

class CopyDb(StubDb):
    """A stub that hands back `sources` and gives added rows what a flush would."""

    def __init__(self, first_result, sources):
        super().__init__(first_result)
        self.query_chain.all.return_value = sources
        self.added = []
        self.rolled_back = False

    def add(self, row):
        self.added.append(row)

    def refresh(self, row):
        row.id = row.id or uuid.uuid4()
        row.created_at = row.created_at or datetime.now(timezone.utc)

    def rollback(self):
        self.rolled_back = True

def source_item(**overrides):
    fields = dict(
        id=uuid.uuid4(), user_id=USER_ID, name='Lamp', description='the blue one',
        price=40.0, url='https://example.com/lamp', image=f'{BUCKET}wishlist_images/a.png',
        image_fit='cover', priority=3, is_contribution=False, owner_seed_amount=None,
        claimed_by_user_id=uuid.uuid4(),
    )
    fields.update(overrides)
    return SimpleNamespace(**fields)

@pytest.fixture
def copy_db():
    def install(sources):
        stub = CopyDb(make_user(), sources)
        app.dependency_overrides[get_db] = lambda: stub
        return stub
    yield install
    app.dependency_overrides.clear()

# Copy -----------------------------------------------------------------------

def test_a_copy_carries_what_the_owner_wrote_but_not_the_claim(client, copy_db, s3):
    source = source_item()
    db = copy_db([source])
    target = uuid.uuid4()

    response = client.post(
        '/wishlist/copy',
        headers=bearer(),
        json={'item_ids': [str(source.id)], 'wishlist_id': str(target)},
    )

    assert response.status_code == 200
    [copy] = db.added
    assert copy.wishlist_id == target
    assert (copy.name, copy.price, copy.priority, copy.image_fit) == ('Lamp', 40.0, 3, 'cover')
    assert copy.claimed_by_user_id is None
    body = response.json()[0]
    assert body['is_claimed'] is False
    assert body['image_fit'] == 'cover'

def test_a_copy_gets_its_own_image_file(client, copy_db, s3):
    source = source_item()
    db = copy_db([source])

    client.post(
        '/wishlist/copy',
        headers=bearer(),
        json={'item_ids': [str(source.id)], 'wishlist_id': str(uuid.uuid4())},
    )

    [copy] = db.added
    assert copy.image.startswith(f'{BUCKET}wishlist_images/')
    assert copy.image != source.image
    # the photo, then its small copy
    assert s3.copy_object.call_count == 2

def test_copies_keep_the_order_they_were_sent_in(client, copy_db, s3):
    """Lists are read back by created_at, so equal times would shuffle them."""
    first, second, third = (source_item(name=name) for name in ('a', 'b', 'c'))
    db = copy_db([third, first, second])
    client.post(
        '/wishlist/copy',
        headers=bearer(),
        json={'item_ids': [str(i.id) for i in (first, second, third)], 'wishlist_id': str(uuid.uuid4())},
    )
    by_time = sorted(db.added, key=lambda copy: copy.created_at)
    assert [copy.name for copy in by_time] == ['a', 'b', 'c']
    assert len({copy.created_at for copy in db.added}) == 3

def test_nothing_to_copy_is_a_404(client, copy_db, s3):
    copy_db([])
    response = client.post(
        '/wishlist/copy',
        headers=bearer(),
        json={'item_ids': [str(uuid.uuid4())], 'wishlist_id': str(uuid.uuid4())},
    )
    assert response.status_code == 404

def test_copy_needs_a_login(client, copy_db):
    copy_db([source_item()])
    response = client.post(
        '/wishlist/copy',
        json={'item_ids': [str(uuid.uuid4())], 'wishlist_id': str(uuid.uuid4())},
    )
    assert response.status_code in (401, 403)

@pytest.mark.parametrize('count', [0, MAX_ITEMS_PER_COPY + 1])
def test_copy_size_is_bounded(client, copy_db, count):
    copy_db([])
    response = client.post(
        '/wishlist/copy',
        headers=bearer(),
        json={'item_ids': [str(uuid.uuid4()) for _ in range(count)], 'wishlist_id': str(uuid.uuid4())},
    )
    assert response.status_code == 422

def test_only_images_in_our_bucket_are_copied(s3):
    with pytest.raises(ValueError):
        s3_service.copy_file_in_s3('https://elsewhere.example.com/a.png')
    s3.copy_object.assert_not_called()

# Image fit ------------------------------------------------------------------

def test_an_unknown_image_fit_is_refused(client, use_db, s3):
    use_db(make_user())
    response = client.post(
        '/wishlist/',
        headers=bearer(),
        data={'name': 'Lamp', 'image_fit': 'stretch'},
    )
    assert response.status_code == 400
