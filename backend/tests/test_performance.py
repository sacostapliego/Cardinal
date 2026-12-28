"""
The performance changes: small photo copies, year-long image caching, the
single item-page request and grouped item counts.

Uses the same stub database and mocked bucket as test_security.py. See
design/backend/improving-performance.md for why each exists.
"""

import io
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError
from fastapi import UploadFile
from PIL import Image

from main import app
from models.base import get_db
from models.item import WishListItem
from models.user import User
from services import s3_service
from services.item_counts import item_counts
from tests.test_item_serializer import make_item
from tests.test_security import (  # noqa: F401  (fixtures are used by name)
    USER_ID, StubDb, bearer, client, fresh_rate_limits, make_user, png_bytes, s3, use_db
)

BUCKET = 'https://test-bucket.s3.amazonaws.com/'
IMAGE_URL = f'{BUCKET}wishlist_images/a.png'

def image_bytes(size, mode='RGB', fmt='PNG') -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size).save(buffer, format=fmt)
    return buffer.getvalue()

def not_found() -> ClientError:
    return ClientError({'Error': {'Code': 'NoSuchKey'}}, 'GetObject')

# Small copies ---------------------------------------------------------------

def test_the_small_copy_sits_beside_the_original_as_webp():
    assert s3_service.small_key('wishlist_images/abc.png') == 'small/wishlist_images/abc.webp'
    assert s3_service.small_key('abc.jpg') == 'small/abc.webp'

def test_a_small_copy_fits_the_box_and_keeps_its_shape():
    small = Image.open(io.BytesIO(s3_service.make_small_image(image_bytes((2400, 1200), fmt='JPEG'))))
    assert small.format == 'WEBP'
    assert small.size == (512, 256)

def test_a_small_copy_keeps_a_transparent_background():
    small = Image.open(io.BytesIO(s3_service.make_small_image(image_bytes((800, 800), mode='RGBA'))))
    assert small.mode == 'RGBA'

def test_a_small_photo_is_not_enlarged():
    small = Image.open(io.BytesIO(s3_service.make_small_image(image_bytes((100, 50)))))
    assert small.size == (100, 50)

def upload(content: bytes) -> UploadFile:
    return UploadFile(file=io.BytesIO(content), filename='a.png')

def test_an_item_photo_upload_stores_a_small_copy(s3):
    url = s3_service.upload_file_to_s3(
        upload(png_bytes((1000, 1000))), folder='wishlist_images', small_copy=True
    )

    keys = [call.kwargs['Key'] for call in s3.put_object.call_args_list]
    key = url[len(BUCKET):]
    assert keys == [key, s3_service.small_key(key)]

def test_other_uploads_store_no_small_copy(s3):
    s3_service.upload_file_to_s3(upload(png_bytes()), folder='profile_pictures')
    assert s3.put_object.call_count == 1

def test_a_failed_small_copy_does_not_fail_the_upload(s3):
    s3.put_object.side_effect = [None, ClientError({'Error': {'Code': 'Boom'}}, 'PutObject')]
    url = s3_service.upload_file_to_s3(upload(png_bytes()), small_copy=True)
    assert url.startswith(BUCKET)

def test_deleting_an_image_deletes_its_small_copy(s3):
    assert s3_service.delete_file_from_s3(IMAGE_URL)
    keys = [call.kwargs['Key'] for call in s3.delete_object.call_args_list]
    assert keys == ['wishlist_images/a.png', 'small/wishlist_images/a.webp']

def test_copying_an_image_copies_its_small_copy(s3):
    new_url = s3_service.copy_file_in_s3(IMAGE_URL, folder='wishlist_images')
    new_key = new_url[len(BUCKET):]
    [original, small] = s3.copy_object.call_args_list
    assert original.kwargs['Key'] == new_key
    assert small.kwargs['Key'] == s3_service.small_key(new_key)
    assert small.kwargs['CopySource']['Key'] == 'small/wishlist_images/a.webp'

def test_copying_an_image_without_a_small_copy_still_works(s3):
    s3.copy_object.side_effect = [None, not_found()]
    assert s3_service.copy_file_in_s3(IMAGE_URL).startswith(BUCKET)

# Serving --------------------------------------------------------------------

def image_item(is_public=False):
    return SimpleNamespace(id=uuid.uuid4(), image=IMAGE_URL, wishlist=SimpleNamespace(is_public=is_public))

def stored(content_type='image/png'):
    return {'ContentType': content_type, 'Body': io.BytesIO(b'x')}

def test_a_tokened_image_is_cached_for_a_year(client, use_db, s3):
    item = image_item()
    use_db(item)
    s3.get_object.return_value = stored()
    token = s3_service.image_token(IMAGE_URL)

    response = client.get(f'/wishlist/{item.id}/image?t={token}')
    assert response.headers['Cache-Control'] == 'private, max-age=31536000, immutable'

def test_size_small_serves_the_small_copy(client, use_db, s3):
    item = image_item()
    use_db(item)
    s3.get_object.return_value = stored('image/webp')
    token = s3_service.image_token(IMAGE_URL)

    response = client.get(f'/wishlist/{item.id}/image?t={token}&size=small')
    assert response.status_code == 200
    assert s3.get_object.call_args.kwargs['Key'] == 'small/wishlist_images/a.webp'
    assert 'immutable' in response.headers['Cache-Control']

def test_size_small_makes_the_missing_copy_of_an_older_photo(client, use_db, s3):
    item = image_item()
    use_db(item)
    original = {'ContentType': 'image/png', 'Body': io.BytesIO(image_bytes((1000, 1000)))}
    s3.get_object.side_effect = [not_found(), original]
    token = s3_service.image_token(IMAGE_URL)

    response = client.get(f'/wishlist/{item.id}/image?t={token}&size=small')
    assert response.status_code == 200
    assert Image.open(io.BytesIO(response.content)).size == (512, 512)
    assert s3.put_object.call_args.kwargs['Key'] == 'small/wishlist_images/a.webp'

def test_size_small_still_needs_the_token(client, use_db, s3):
    item = image_item()
    use_db(item)
    s3.get_object.return_value = stored()
    assert client.get(f'/wishlist/{item.id}/image?size=small').status_code == 404

def test_only_small_is_a_size(client, use_db, s3):
    item = image_item(is_public=True)
    use_db(item)
    assert client.get(f'/wishlist/{item.id}/image?size=huge').status_code == 422

# Item view ------------------------------------------------------------------

WISHLIST_ID = uuid.uuid4()

class ByModelDb(StubDb):
    """Answers a query for a User with `user`, and any other with `item`."""

    def __init__(self, item, user=None):
        super().__init__(item)
        self.user_chain = MagicMock()
        self.user_chain.filter.return_value = self.user_chain
        self.user_chain.first.return_value = user

    def query(self, *args):
        return self.user_chain if args and args[0] is User else self.query_chain

@pytest.fixture
def view_db():
    def install(item, user=None):
        stub = ByModelDb(item, user)
        app.dependency_overrides[get_db] = lambda: stub
        return stub
    yield install
    app.dependency_overrides.clear()

def listed_item(is_public, owner_id=USER_ID):
    owner = SimpleNamespace(name='Dana', username='dana')
    wishlist = SimpleNamespace(
        id=WISHLIST_ID, user_id=owner_id, is_public=is_public, title='Birthday',
        color='#123456', visibility_mode='blind', user=owner,
    )
    return make_item(user_id=owner_id, wishlist_id=WISHLIST_ID, wishlist=wishlist)

def test_the_owner_gets_the_item_and_its_list_in_one_request(client, view_db):
    item = listed_item(is_public=False)
    view_db(item, make_user())

    response = client.get(f'/wishlist/{item.id}/view?wishlist_id={WISHLIST_ID}', headers=bearer())
    assert response.status_code == 200
    body = response.json()
    assert body['is_owner'] is True
    assert body['item']['id'] == str(item.id)
    assert (body['wishlist_title'], body['wishlist_color'], body['owner_name']) == ('Birthday', '#123456', 'Dana')

def test_anyone_can_view_an_item_on_a_shared_list(client, view_db):
    item = listed_item(is_public=True, owner_id=uuid.uuid4())
    view_db(item)

    response = client.get(f'/wishlist/{item.id}/view')
    assert response.status_code == 200
    assert response.json()['is_owner'] is False

def test_an_item_on_someone_elses_private_list_is_not_found(client, view_db):
    item = listed_item(is_public=False, owner_id=uuid.uuid4())
    view_db(item, make_user())

    assert client.get(f'/wishlist/{item.id}/view', headers=bearer()).status_code == 404
    assert client.get(f'/wishlist/{item.id}/view').status_code == 404

def test_an_item_asked_for_under_the_wrong_list_is_not_found(client, view_db):
    item = listed_item(is_public=True)
    view_db(item)
    assert client.get(f'/wishlist/{item.id}/view?wishlist_id={uuid.uuid4()}').status_code == 404

def test_an_expired_login_is_told_so_rather_than_shown_a_missing_item(client, view_db):
    item = listed_item(is_public=False)
    view_db(item, make_user())
    response = client.get(f'/wishlist/{item.id}/view', headers={'Authorization': 'Bearer expired'})
    assert response.status_code == 401

def test_a_missing_item_is_not_found(client, view_db):
    view_db(None)
    assert client.get(f'/wishlist/{uuid.uuid4()}/view').status_code == 404

# Item counts ----------------------------------------------------------------

def test_item_counts_is_one_grouped_query():
    db = MagicMock()
    a, b = uuid.uuid4(), uuid.uuid4()
    chain = db.query.return_value.filter.return_value.group_by.return_value
    chain.all.return_value = [(a, 3)]

    counts = item_counts(db, [a, b])

    assert db.query.call_count == 1
    assert counts.get(a, 0) == 3 and counts.get(b, 0) == 0

def test_item_counts_of_no_lists_asks_nothing():
    db = MagicMock()
    assert item_counts(db, []) == {}
    db.query.assert_not_called()

def test_item_counts_groups_by_list():
    from sqlalchemy.orm import Query
    query = Query([WishListItem.wishlist_id]).filter(WishListItem.wishlist_id.in_([uuid.uuid4()]))
    sql = str(query.group_by(WishListItem.wishlist_id))
    assert 'GROUP BY wishlist_items.wishlist_id' in sql
