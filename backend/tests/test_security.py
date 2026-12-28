"""
The access rules, tested through the real routes.

No database and no S3: `get_db` is replaced by a stub and `s3_client` by a mock,
so these run anywhere. What they pin down is who gets refused and why, which is
exactly what a stub can show. They cannot show that a real query returns the right
rows, so the one query rule that matters here is asserted on the SQL itself.
"""

import base64
import inspect
import io
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import bcrypt
import jwt
import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from PIL import Image

from main import app
from middleware.auth import JWT_SECRET, session_stamp
from models import limits
from models.base import get_db
from models.item import WishListItem
from routes import auth as auth_routes
from routes import items as item_routes
from routes import wishlists as wishlist_routes
from services import s3_service
from services.rate_limit import limiter
from services.s3_service import MAX_UPLOAD_BYTES, image_response

USER_ID = uuid.uuid4()
OTHER_WISHLIST_ID = uuid.uuid4()
PASSWORD = 'correct horse battery staple'
PASSWORD_HASH = bcrypt.hashpw(PASSWORD.encode('utf-8'), bcrypt.gensalt(4)).decode('utf-8')

def png_bytes(size=(4, 4)) -> bytes:
    buffer = io.BytesIO()
    Image.new('RGB', size, (200, 30, 30)).save(buffer, 'PNG')
    return buffer.getvalue()

def make_user(**overrides) -> SimpleNamespace:
    fields = dict(
        id=USER_ID, email='a@example.com', username='a', name='A', pfp=None,
        password=PASSWORD_HASH, is_active=True, created_at=datetime.now(timezone.utc),
        hat_size=None, shirt_size=None, pants_size=None, shoe_size=None,
        ring_size=None, dress_size=None, jacket_size=None,
    )
    fields.update(overrides)
    return SimpleNamespace(**fields)

def token_for(user, **claims) -> str:
    payload = {
        'sub': str(user.id),
        'sid': session_stamp(user),
        'exp': datetime.now(timezone.utc) + timedelta(days=1),
    }
    payload.update(claims)
    return jwt.encode(payload, JWT_SECRET, algorithm='HS256')

def bearer(user=None, **claims) -> dict:
    return {'Authorization': f'Bearer {token_for(user or make_user(), **claims)}'}

class StubDb:
    """Every query answers with `first_result`, whatever it asked for."""

    def __init__(self, first_result):
        self.query_chain = MagicMock()
        self.query_chain.filter.return_value = self.query_chain
        self.query_chain.options.return_value = self.query_chain
        self.query_chain.order_by.return_value = self.query_chain
        self.query_chain.group_by.return_value = self.query_chain
        self.query_chain.offset.return_value = self.query_chain
        self.query_chain.limit.return_value = self.query_chain
        self.query_chain.first.return_value = first_result
        self.query_chain.all.return_value = []
        self.query_chain.count.return_value = 0
        self.committed = False
        self.commit_error = None
        self.deleted = []
        self.closed = False

    def close(self):
        self.closed = True

    def query(self, *args):
        return self.query_chain

    def add(self, row):
        pass

    def delete(self, row):
        self.deleted.append(row)

    def commit(self):
        if self.commit_error:
            raise self.commit_error
        self.committed = True

    def refresh(self, row):
        pass

@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)

@pytest.fixture
def use_db():
    def install(first_result):
        stub = StubDb(first_result)
        app.dependency_overrides[get_db] = lambda: stub
        return stub
    yield install
    app.dependency_overrides.clear()

@pytest.fixture
def s3(monkeypatch):
    mock = MagicMock()
    monkeypatch.setattr(s3_service, 's3_client', mock)
    return mock

@pytest.fixture(autouse=True)
def fresh_rate_limits():
    limiter.reset()
    yield
    limiter.reset()

# Removed routes -------------------------------------------------------------

@pytest.mark.parametrize('method, path', [
    ('get', '/users/'),
    ('post', '/users/'),
    ('get', f'/users/{USER_ID}'),
])
def test_anonymous_user_routes_are_gone(client, method, path):
    assert getattr(client, method)(path).status_code in (404, 405)

def test_the_public_user_route_does_not_expose_email(client, use_db):
    use_db(make_user())
    response = client.get(f'/users/public/{USER_ID}')
    assert response.status_code == 200
    assert 'email' not in response.json()

# Private lists --------------------------------------------------------------

def test_user_items_are_limited_to_public_lists(client, use_db):
    db = use_db(None)
    assert client.get(f'/wishlist/user/{USER_ID}').status_code == 200

    conditions = [str(arg) for call in db.query_chain.filter.call_args_list for arg in call.args]
    assert any('is_public' in condition for condition in conditions)

# Tokens ---------------------------------------------------------------------

def test_new_tokens_last_ninety_days():
    token = auth_routes.create_access_token({'sub': 'x'})
    payload = jwt.decode(token, JWT_SECRET, algorithms=['HS256'])
    lifetime = datetime.fromtimestamp(payload['exp'], timezone.utc) - datetime.now(timezone.utc)
    assert timedelta(days=89, hours=23) < lifetime <= timedelta(days=90)

def test_a_current_token_is_accepted(client, use_db):
    user = make_user()
    use_db(user)
    assert client.get('/users/me', headers=bearer(user)).status_code == 200

def test_a_token_from_before_the_stamp_is_rejected(client, use_db):
    use_db(make_user())
    old_token = jwt.encode(
        {'sub': str(USER_ID), 'exp': datetime.now(timezone.utc) + timedelta(days=9000)},
        JWT_SECRET,
        algorithm='HS256'
    )
    response = client.get('/users/me', headers={'Authorization': f'Bearer {old_token}'})
    assert response.status_code == 401

def test_changing_the_password_signs_out_old_tokens(client, use_db):
    headers = bearer(make_user())
    use_db(make_user(password='a-different-hash'))
    assert client.get('/users/me', headers=headers).status_code == 401

def test_an_inactive_account_is_rejected(client, use_db):
    user = make_user(is_active=False)
    use_db(user)
    assert client.get('/users/me', headers=bearer(user)).status_code == 401

def test_a_deleted_account_is_rejected(client, use_db):
    headers = bearer(make_user())
    use_db(None)
    assert client.get('/users/me', headers=headers).status_code == 401

def test_a_bad_token_falls_back_to_anonymous_on_optional_routes(client, use_db):
    use_db(None)
    response = client.get(
        f'/wishlist/user/{USER_ID}',
        headers={'Authorization': 'Bearer not-a-token'}
    )
    assert response.status_code == 200

@pytest.mark.parametrize('form', [
    {'password': 'new-password'},
    {'password': 'new-password', 'current_password': 'wrong'},
])
def test_changing_the_password_needs_the_current_one(client, use_db, form):
    user = make_user()
    db = use_db(user)
    response = client.put(f'/users/{USER_ID}', headers=bearer(user), data=form)
    assert response.status_code == 403
    assert not db.committed

# Uploads --------------------------------------------------------------------

def test_html_is_refused_whatever_it_claims_to_be(client, use_db, s3):
    user = make_user()
    use_db(user)
    response = client.put(
        f'/users/{USER_ID}',
        headers=bearer(user),
        files={'profile_picture': ('photo.png', b'<script>alert(1)</script>', 'image/png')}
    )
    assert response.status_code == 400
    s3.put_object.assert_not_called()

def test_a_refused_upload_keeps_the_existing_image(client, use_db, s3):
    existing = 'https://test-bucket.s3.amazonaws.com/profile_pictures/old.png'
    user = make_user(pfp=existing)
    use_db(user)
    client.put(
        f'/users/{USER_ID}',
        headers=bearer(user),
        files={'profile_picture': ('photo.png', b'not an image', 'image/png')}
    )
    assert user.pfp == existing
    s3.delete_object.assert_not_called()

def test_extension_and_type_come_from_the_file_itself(client, use_db, s3):
    user = make_user()
    use_db(user)
    response = client.put(
        f'/users/{USER_ID}',
        headers=bearer(user),
        files={'profile_picture': ('evil.html', png_bytes(), 'text/html')}
    )
    assert response.status_code == 200
    stored = s3.put_object.call_args.kwargs
    assert stored['Key'].endswith('.png')
    assert stored['ContentType'] == 'image/png'

def test_a_huge_canvas_in_a_small_file_is_refused(client, use_db, s3):
    user = make_user()
    use_db(user)
    response = client.put(
        f'/users/{USER_ID}',
        headers=bearer(user),
        files={'profile_picture': ('big.png', png_bytes((6000, 6000)), 'image/png')}
    )
    assert response.status_code == 413
    s3.put_object.assert_not_called()

def test_an_oversized_request_is_stopped(client):
    # Sent as a stream, so there is no Content-Length for the limit to rely on.
    def body():
        for _ in range(12):
            yield b'x' * (1024 * 1024)

    response = client.post(
        '/auth/login',
        content=body(),
        headers={'Content-Type': 'application/json'}
    )
    assert response.status_code == 413

def test_stored_html_is_never_served_as_html():
    response = image_response({'ContentType': 'text/html', 'Body': io.BytesIO(b'<script>')})
    assert response.media_type == 'application/octet-stream'
    assert response.headers['X-Content-Type-Options'] == 'nosniff'

def test_stored_images_keep_their_type():
    response = image_response({'ContentType': 'image/png', 'Body': io.BytesIO(png_bytes())})
    assert response.media_type == 'image/png'

# Background removal ---------------------------------------------------------

def test_background_removal_needs_a_login(client, use_db):
    use_db(None)
    response = client.post(
        '/wishlist/process-image/remove-background',
        files={'image': ('a.png', png_bytes(), 'image/png')}
    )
    assert response.status_code == 401

def test_background_removal_is_size_bounded(client, use_db):
    user = make_user()
    use_db(user)
    response = client.post(
        '/wishlist/process-image/remove-background',
        headers=bearer(user),
        files={'image': ('a.png', png_bytes((3000, 1500)), 'image/png')}
    )
    assert response.status_code == 200

    encoded = response.json()['image_data_url'].split(',', 1)[1]
    assert Image.open(io.BytesIO(base64.b64decode(encoded))).size == (1200, 600)

def test_background_removal_keeps_white_inside_the_product():
    # A white sheet with a dark ring whose middle is also white
    img = Image.new('RGB', (40, 40), (255, 255, 255))
    for x in range(10, 30):
        for y in range(10, 30):
            if x in (10, 29) or y in (10, 29):
                img.putpixel((x, y), (20, 20, 20))
    buffer = io.BytesIO()
    img.save(buffer, 'PNG')

    result = Image.open(io.BytesIO(item_routes._remove_white_background(buffer.getvalue())))
    assert result.getpixel((0, 0))[3] == 0          # background
    assert result.getpixel((39, 20))[3] == 0        # background on another edge
    assert result.getpixel((10, 10))[3] == 255      # the ring
    assert result.getpixel((20, 20)) == (255, 255, 255, 255)  # white inside the ring

def test_background_removal_keeps_existing_transparency():
    img = Image.new('RGBA', (10, 10), (200, 30, 30, 255))
    img.putpixel((5, 5), (200, 30, 30, 0))
    buffer = io.BytesIO()
    img.save(buffer, 'PNG')

    result = Image.open(io.BytesIO(item_routes._remove_white_background(buffer.getvalue())))
    assert result.getpixel((5, 5))[3] == 0
    assert result.getpixel((0, 0))[3] == 255

# Item rules -----------------------------------------------------------------

def test_an_item_cannot_be_put_on_someone_elses_list(client, use_db):
    # The stub answers None to the ownership lookup, but auth needs the user.
    user = make_user()
    db = use_db(user)
    db.query_chain.first.side_effect = [user, None]
    response = client.post(
        '/wishlist/',
        headers=bearer(user),
        data={'name': 'Planted', 'wishlist_id': str(OTHER_WISHLIST_ID)}
    )
    assert response.status_code == 404
    assert not db.committed

def test_an_item_cannot_be_moved_onto_someone_elses_list(client, use_db):
    user = make_user()
    item = SimpleNamespace(id=uuid.uuid4(), image=None)
    db = use_db(user)
    db.query_chain.first.side_effect = [user, item, None]
    response = client.put(
        f'/wishlist/{item.id}',
        headers=bearer(user),
        data={'wishlist_id': str(OTHER_WISHLIST_ID)}
    )
    assert response.status_code == 404
    assert not db.committed

@pytest.mark.parametrize('url', ['javascript:alert(1)', ' JavaScript:alert(1)', 'data:text/html,x'])
def test_item_links_must_be_web_addresses(client, use_db, url):
    user = make_user()
    use_db(user)
    response = client.post(
        '/wishlist/',
        headers=bearer(user),
        data={'name': 'Item', 'url': url}
    )
    assert response.status_code == 400

@pytest.mark.parametrize('url', ['https://example.com/a', 'http://example.com', 'amazon.com/thing', ''])
def test_ordinary_links_are_allowed(url):
    item_routes._validate_item_url(url)

# Rate limits ----------------------------------------------------------------

def test_login_is_limited_per_address(client, use_db):
    use_db(None)
    body = {'email': 'a@example.com', 'password': 'wrong'}
    headers = {'CF-Connecting-IP': '203.0.113.1'}

    statuses = [
        client.post('/auth/login', json={**body, 'email': f'{i}@example.com'}, headers=headers).status_code
        for i in range(11)
    ]

    assert statuses == [401] * 10 + [429]

def test_one_visitor_does_not_use_up_anothers_limit(client, use_db):
    use_db(None)
    for i in range(11):
        client.post(
            '/auth/login',
            json={'email': f'{i}@example.com', 'password': 'wrong'},
            headers={'CF-Connecting-IP': '203.0.113.1'}
        )

    response = client.post(
        '/auth/login',
        json={'email': 'x@example.com', 'password': 'wrong'},
        headers={'CF-Connecting-IP': '203.0.113.2'}
    )
    assert response.status_code == 401

def test_a_made_up_address_header_does_not_dodge_the_limit(client, use_db):
    use_db(None)
    for i in range(10):
        client.post(
            '/auth/login',
            json={'email': f'user{i}@example.com', 'password': 'wrong'},
            headers={'CF-Connecting-IP': '203.0.113.1', 'True-Client-IP': f'198.51.100.{i}'}
        )

    response = client.post(
        '/auth/login',
        json={'email': 'other@example.com', 'password': 'wrong'},
        headers={'CF-Connecting-IP': '203.0.113.1', 'True-Client-IP': '198.51.100.99'}
    )
    assert response.status_code == 429

def test_rotating_addresses_does_not_get_more_guesses_at_one_account(client, use_db):
    use_db(None)
    statuses = [
        client.post(
            '/auth/login',
            json={'email': 'victim@example.com', 'password': 'guess'},
            headers={'CF-Connecting-IP': f'203.0.113.{i}'}
        ).status_code
        for i in range(11)
    ]

    assert statuses == [401] * 10 + [429]

def test_a_right_password_still_works_and_carries_a_stamp(client, use_db):
    user = make_user()
    use_db(user)
    response = client.post('/auth/login', json={'email': user.email, 'password': PASSWORD})
    assert response.status_code == 200

    payload = jwt.decode(response.json()['access_token'], JWT_SECRET, algorithms=['HS256'])
    assert payload['sid'] == session_stamp(user)

# Passwords ------------------------------------------------------------------

def test_a_password_over_72_bytes_is_a_wrong_password_not_a_crash(client, use_db):
    user = make_user()
    use_db(user)
    response = client.post('/auth/login', json={'email': user.email, 'password': 'x' * 100})
    assert response.status_code == 401

def test_login_for_an_unknown_email_still_checks_a_hash(client, use_db, monkeypatch):
    use_db(None)
    checked = []
    real_verify = auth_routes.verify_password
    monkeypatch.setattr(
        auth_routes, 'verify_password',
        lambda plain, hashed: checked.append(hashed) or real_verify(plain, hashed)
    )
    client.post('/auth/login', json={'email': 'nobody@example.com', 'password': 'guess'})
    assert checked == [auth_routes._DUMMY_HASH]

@pytest.mark.parametrize('password', ['short', 'x' * 73])
def test_sign_up_refuses_a_bad_password(client, use_db, password):
    db = use_db(None)
    response = client.post(
        '/auth/register',
        data={'email': 'new@example.com', 'username': 'new', 'password': password}
    )
    assert response.status_code == 400
    assert not db.committed

def test_a_new_password_must_be_long_enough(client, use_db):
    user = make_user()
    db = use_db(user)
    response = client.put(
        f'/users/{USER_ID}',
        headers=bearer(user),
        data={'password': 'short', 'current_password': PASSWORD}
    )
    assert response.status_code == 400
    assert not db.committed

@pytest.mark.parametrize('form', [
    {'email': 'thief@example.com'},
    {'email': 'thief@example.com', 'current_password': 'wrong'},
])
def test_changing_the_email_needs_the_current_password(client, use_db, form):
    user = make_user()
    db = use_db(user)
    response = client.put(f'/users/{USER_ID}', headers=bearer(user), data=form)
    assert response.status_code == 403
    assert not db.committed

def test_sending_the_same_email_back_needs_no_password(client, use_db):
    user = make_user()
    use_db(user)
    response = client.put(f'/users/{USER_ID}', headers=bearer(user), data={'email': user.email})
    assert response.status_code == 200

# Errors ---------------------------------------------------------------------

def test_a_database_error_is_not_sent_to_the_client(client, use_db):
    user = make_user()
    db = use_db(user)
    db.commit_error = RuntimeError('INSERT INTO wishlist_items secret_column')
    response = client.post('/wishlist/', headers=bearer(user), data={'name': 'Item'})
    assert response.status_code == 500
    assert 'secret_column' not in response.text

# Blind lists ----------------------------------------------------------------

def test_an_owner_claiming_their_own_item_is_not_told_it_is_claimed(client, use_db):
    user = make_user()
    item = SimpleNamespace(
        id=uuid.uuid4(), user_id=USER_ID, wishlist_id=uuid.uuid4(), is_contribution=False,
        claimed_by_user_id=uuid.uuid4(), claimed_by_guest_session_id=None, claimed_by_name=None,
    )
    wishlist = SimpleNamespace(id=item.wishlist_id, is_public=True, visibility_mode='blind')
    db = use_db(user)
    db.query_chain.first.side_effect = [user, item, wishlist]
    response = client.post(f'/wishlist/{item.id}/claim', headers=bearer(user))
    assert response.status_code == 400
    assert response.json()['detail'] == 'You cannot claim an item on your own list'
    assert not db.committed

# Images ---------------------------------------------------------------------

IMAGE_URL = 'https://test-bucket.s3.amazonaws.com/wishlist_images/a.png'

def image_item(is_public):
    return SimpleNamespace(
        id=uuid.uuid4(), image=IMAGE_URL,
        wishlist=SimpleNamespace(is_public=is_public)
    )

def test_a_private_item_image_needs_its_token(client, use_db, s3):
    item = image_item(is_public=False)
    use_db(item)
    s3.get_object.return_value = {'ContentType': 'image/png', 'Body': io.BytesIO(png_bytes())}

    assert client.get(f'/wishlist/{item.id}/image').status_code == 404
    assert client.get(f'/wishlist/{item.id}/image?t=guess').status_code == 404
    token = s3_service.image_token(IMAGE_URL)
    assert client.get(f'/wishlist/{item.id}/image?t={token}').status_code == 200

def test_a_shared_item_image_loads_for_anyone(client, use_db, s3):
    item = image_item(is_public=True)
    use_db(item)
    s3.get_object.return_value = {'ContentType': 'image/png', 'Body': io.BytesIO(png_bytes())}
    assert client.get(f'/wishlist/{item.id}/image').status_code == 200

def test_a_private_list_thumbnail_needs_its_token(client, use_db, s3):
    wishlist = SimpleNamespace(id=uuid.uuid4(), thumbnail_image=IMAGE_URL, is_public=False)
    use_db(wishlist)
    s3.get_object.return_value = {'ContentType': 'image/png', 'Body': io.BytesIO(png_bytes())}

    assert client.get(f'/wishlists/{wishlist.id}/thumbnail').status_code == 404
    token = s3_service.image_token(IMAGE_URL)
    assert client.get(f'/wishlists/{wishlist.id}/thumbnail?t={token}').status_code == 200

def test_only_an_image_loaded_with_its_token_is_cached(client, use_db, s3):
    item = image_item(is_public=True)
    use_db(item)
    s3.get_object.side_effect = lambda **_: {
        'ContentType': 'image/png', 'Body': io.BytesIO(png_bytes())
    }

    with_token = client.get(
        f'/wishlist/{item.id}/image', params={'t': s3_service.image_token(item.image)}
    )
    assert 'immutable' in with_token.headers['Cache-Control']
    assert 'Origin' in with_token.headers['Vary']

    # This URL stays the same when the image is replaced, so it must not be kept
    for params in ({}, {'t': 'wrong'}):
        response = client.get(f'/wishlist/{item.id}/image', params=params)
        assert response.status_code == 200
        assert response.headers['Cache-Control'] == 'private, no-cache'

@pytest.mark.parametrize('method', ['post', 'delete'])
def test_a_claim_does_not_move_the_edit_time(client, use_db, method):
    claimer = make_user()
    item = SimpleNamespace(
        id=uuid.uuid4(), user_id=uuid.uuid4(), wishlist_id=uuid.uuid4(), is_contribution=False,
        claimed_by_user_id=claimer.id if method == 'delete' else None,
        claimed_by_guest_session_id=None, claimed_by_name=None
    )
    db = use_db(None)
    db.query_chain.first.side_effect = [claimer, item, SimpleNamespace(visibility_mode='blind')]

    response = getattr(client, method)(f'/wishlist/{item.id}/claim', headers=bearer(claimer))

    assert response.status_code == 200
    # The column set to itself, which keeps the model's onupdate from firing
    changes = db.query_chain.update.call_args.args[0]
    assert changes['updated_at'] is WishListItem.updated_at

def test_the_second_of_two_people_claiming_at_once_is_refused(client, use_db):
    claimer = make_user()
    # Free when it was read, taken by the time of the update
    item = SimpleNamespace(
        id=uuid.uuid4(), user_id=uuid.uuid4(), wishlist_id=uuid.uuid4(), is_contribution=False,
        claimed_by_user_id=None, claimed_by_guest_session_id=None, claimed_by_name=None
    )
    db = use_db(None)
    db.query_chain.first.side_effect = [claimer, item, SimpleNamespace(visibility_mode='blind')]
    db.query_chain.update.return_value = 0

    response = client.post(f'/wishlist/{item.id}/claim', headers=bearer(claimer))
    assert response.status_code == 400
    assert response.json()['detail'] == 'Item is already claimed'

@pytest.mark.parametrize('email', ['not-an-email', 'a@', '@example.com', ''])
def test_sign_up_and_profile_refuse_a_bad_email(client, use_db, email):
    user = make_user()
    use_db(user)
    form = {'email': email or ' ', 'username': 'new', 'password': PASSWORD}
    response = client.post('/auth/register', data=form)
    assert (response.status_code, response.json()['detail']) == (400, 'Enter a valid email address')

    response = client.put(
        f'/users/{user.id}', data={'email': email or ' ', 'current_password': PASSWORD}, headers=bearer(user)
    )
    assert (response.status_code, response.json()['detail']) == (400, 'Enter a valid email address')

def test_emails_are_stored_one_way():
    assert auth_routes.normalize_email(' Bob@GMAIL.com ') == 'bob@gmail.com'

def test_the_same_email_in_capitals_is_not_a_change(client, use_db):
    user = make_user()
    use_db(user)
    response = client.put(f'/users/{user.id}', data={'email': user.email.upper()}, headers=bearer(user))
    assert response.status_code == 200
    assert user.email == 'a@example.com'

def test_replacing_an_image_changes_its_token():
    other = IMAGE_URL.replace('a.png', 'b.png')
    assert s3_service.image_token(IMAGE_URL) != s3_service.image_token(other)

def test_a_failed_list_delete_keeps_its_images(client, use_db, s3):
    user = make_user()
    wishlist = SimpleNamespace(
        id=uuid.uuid4(), thumbnail_image=IMAGE_URL,
        items=[SimpleNamespace(image=IMAGE_URL)]
    )
    db = use_db(user)
    db.query_chain.first.side_effect = [user, wishlist]
    db.commit_error = RuntimeError('foreign key')
    response = client.delete(f'/wishlists/{wishlist.id}', headers=bearer(user))
    assert response.status_code == 500
    s3.delete_object.assert_not_called()

def test_a_list_delete_removes_its_images_after_the_commit(client, use_db, s3):
    user = make_user()
    wishlist = SimpleNamespace(
        id=uuid.uuid4(), thumbnail_image=IMAGE_URL,
        items=[SimpleNamespace(image=IMAGE_URL.replace('a.png', 'b.png'))]
    )
    db = use_db(user)
    db.query_chain.first.side_effect = [user, wishlist]
    response = client.delete(f'/wishlists/{wishlist.id}', headers=bearer(user))
    assert response.status_code == 200
    assert db.committed
    # Two images, each with its small copy
    assert s3.delete_object.call_count == 4

def test_deleting_an_account_removes_its_item_images(client, use_db, s3):
    user = make_user(
        pfp=IMAGE_URL,
        wishlist_items=[SimpleNamespace(image=IMAGE_URL.replace('a.png', 'b.png'))],
        wishlists=[SimpleNamespace(thumbnail_image=None)],
    )
    use_db(user)
    response = client.delete(f'/users/{USER_ID}', headers=bearer(user))
    assert response.status_code == 200
    # Two images, each with its small copy
    assert s3.delete_object.call_count == 4

# Guest sessions -------------------------------------------------------------

def test_a_full_list_makes_room_for_a_new_guest(use_db):
    from services.guest_session import MAX_SESSIONS_PER_WISHLIST, create_guest_session

    idle = SimpleNamespace(id=uuid.uuid4())
    db = use_db(idle)
    db.query_chain.count.return_value = MAX_SESSIONS_PER_WISHLIST
    db.query_chain.order_by.return_value = db.query_chain

    _, token = create_guest_session(db, uuid.uuid4(), 'Aunt May')
    assert db.deleted == [idle]
    assert token

def test_a_full_list_of_active_guests_still_refuses(use_db):
    from fastapi import HTTPException
    from services.guest_session import MAX_SESSIONS_PER_WISHLIST, create_guest_session

    db = use_db(None)
    db.query_chain.count.return_value = MAX_SESSIONS_PER_WISHLIST
    db.query_chain.order_by.return_value = db.query_chain

    with pytest.raises(HTTPException) as refused:
        create_guest_session(db, uuid.uuid4(), 'Aunt May')
    assert refused.value.status_code == 429

# Scraper --------------------------------------------------------------------

def test_only_amazon_links_are_rewritten():
    from services import scraper
    assert scraper.is_amazon_host('www.amazon.co.uk')
    assert scraper.is_amazon_host('a.co')
    assert not scraper.is_amazon_host('www.target.com')
    assert not scraper.is_amazon_host('notamazon.com')

@pytest.mark.parametrize('address', ['127.0.0.1', '10.0.0.5', '169.254.169.254', '::1'])
def test_the_scraper_will_not_fetch_a_private_address(monkeypatch, address):
    from services import page_fetch, scraper
    monkeypatch.setattr(
        page_fetch.socket, 'getaddrinfo',
        lambda *args, **kwargs: [(None, None, None, None, (address, 0))]
    )
    assert scraper.scrape_url('http://internal.example/') == {'error': 'That link cannot be fetched'}

def test_the_scraper_reads_open_graph_and_schema_tags():
    from bs4 import BeautifulSoup
    from services import scraper
    soup = BeautifulSoup(
        '<html><head>'
        '<meta property="og:title" content="Blue Mug">'
        '<meta property="og:image" content="/mug.jpg">'
        '<script type="application/ld+json">{"@type": "Product", "offers": {"price": "12.50"}}</script>'
        '</head></html>',
        'html.parser'
    )
    details = scraper.scrape_generic(soup)
    assert details['name'] == 'Blue Mug'
    assert details['price'] == 12.5
    assert details['image_url'] == '/mug.jpg'
    assert 'description' not in details

def test_the_scraper_finds_a_product_nested_in_a_graph_with_variants():
    from bs4 import BeautifulSoup
    from services import scraper
    soup = BeautifulSoup(
        '<html><head><title>Ignored</title>'
        '<script type="application/ld+json">{"@context": "https://schema.org", "@graph": ['
        '{"@type": "WebPage", "mainEntity": {"@type": ["ProductGroup"], "name": "Rain Jacket &amp; Hood",'
        ' "hasVariant": [{"@type": "Product", "image": [{"@type": "ImageObject", "url": "https://cdn.shop/j.jpg"}],'
        ' "offers": {"@type": "AggregateOffer", "lowPrice": "89,00", "priceCurrency": "EUR"}}]}}'
        ']}</script>'
        '</head></html>',
        'html.parser'
    )
    details = scraper.scrape_generic(soup)
    assert details == {'name': 'Rain Jacket & Hood', 'price': 89.0, 'image_url': 'https://cdn.shop/j.jpg'}

def test_the_scraper_falls_back_to_microdata_and_page_title():
    from bs4 import BeautifulSoup
    from services import scraper
    soup = BeautifulSoup(
        '<html><head><title>Desk Lamp | Lamp Co</title>'
        '<meta property="og:site_name" content="Lamp Co">'
        '<link rel="image_src" href="//cdn.lamp.co/lamp.png">'
        '</head><body><div itemscope itemtype="https://schema.org/Product">'
        '<span itemprop="price" content="1299.00">$1,299</span>'
        '</div></body></html>',
        'html.parser'
    )
    details = scraper.scrape_generic(soup)
    assert details == {'name': 'Desk Lamp', 'price': 1299.0, 'image_url': '//cdn.lamp.co/lamp.png'}

@pytest.mark.parametrize('title, hostname, expected', [
    ('Unisex Crew Neck T-Shirt | UNIQLO US', 'www.uniqlo.com', 'Unisex Crew Neck T-Shirt'),
    ('Paper Towels - 6 Rolls : Target', 'www.target.com', 'Paper Towels - 6 Rolls'),
    ('Shirt | Blue', 'www.uniqlo.com', 'Shirt | Blue'),
])
def test_the_scraper_drops_the_store_name_from_titles(title, hostname, expected):
    from services import scraper
    assert scraper.clean_name(title, None, hostname) == expected

@pytest.mark.parametrize('title, blocked', [
    ('Client Challenge', True), ('Just a moment...', True), ('Access Denied', True),
    ('Essential Popover Hoodie | Abercrombie', False),
])
def test_the_scraper_recognises_bot_check_pages(title, blocked):
    from bs4 import BeautifulSoup
    from services import scraper
    soup = BeautifulSoup(f'<html><head><title>{title}</title></head></html>', 'html.parser')
    assert scraper.is_block_page(soup) is blocked

@pytest.mark.parametrize('text, expected', [
    ('$1,299.00', 1299.0), ('19,99 €', 19.99), ('EUR 1.299,00', 1299.0), ('£1,299', 1299.0),
    ('From $25 - $40', 25.0), (49, 49.0), ('Free', None), ('0.00', None), (None, None),
])
def test_the_scraper_reads_prices_in_any_format(text, expected):
    from services import scraper
    assert scraper.parse_price(text) == expected

# Contribution mode ----------------------------------------------------------

@pytest.mark.parametrize('was_contribution, claimed_by', [
    (False, None), (False, uuid.uuid4()), (True, None),
])
def test_contribution_mode_cannot_be_switched_whatever_the_item_state(
    client, use_db, was_contribution, claimed_by
):
    user = make_user()
    item = SimpleNamespace(
        id=uuid.uuid4(), image=None, is_contribution=was_contribution,
        claimed_by_user_id=claimed_by, claimed_by_guest_session_id=None, claimed_by_name=None,
    )
    db = use_db(user)
    db.query_chain.first.side_effect = [user, item]
    response = client.put(
        f'/wishlist/{item.id}',
        headers=bearer(user),
        data={'is_contribution': str(not was_contribution).lower()}
    )
    assert response.status_code == 400
    assert response.json()['detail'].startswith('Contributions are chosen when an item is added')
    assert not db.committed

# --- small input checks ---

def test_you_cannot_friend_yourself(client, use_db):
    user = make_user()
    use_db(user)
    response = client.post('/friends/request', json={'friendId': str(user.id)}, headers=bearer(user))
    assert response.status_code == 400
    assert 'yourself' in response.json()['detail']

@pytest.mark.parametrize('amount', ['1e999', 'Infinity', 'NaN'])
@pytest.mark.parametrize('method, path', [('post', 'contributions'), ('put', 'contributions/mine')])
def test_a_pledge_must_be_a_real_number(client, use_db, method, path, amount):
    use_db(make_user())
    response = getattr(client, method)(
        f'/wishlist/{uuid.uuid4()}/{path}',
        content='{"amount": %s}' % amount,
        headers={**bearer(), 'Content-Type': 'application/json'}
    )
    assert response.status_code == 422

def test_a_refused_request_does_not_repeat_what_was_sent(client, use_db):
    use_db(None)
    response = client.post('/auth/login', json={'email': 'not-an-email', 'password': 'hunter2hunter2'})
    assert response.status_code == 422
    assert response.json()['errors'][0]['loc'] == ['body', 'email']
    assert response.json()['detail'].startswith('Email')
    response = client.post('/auth/login', json={'password': 'hunter2hunter2'})
    assert response.status_code == 422
    assert 'hunter2' not in response.text

@pytest.mark.parametrize('field', ['price', 'owner_seed_amount'])
def test_an_item_amount_must_be_a_real_number(client, use_db, field):
    use_db(make_user())
    response = client.post('/wishlist/', data={'name': 'Car', field: 'inf'}, headers=bearer())
    assert response.status_code == 422

@pytest.mark.parametrize('path', [
    '/wishlist/', '/wishlists/', f'/wishlist/user/{USER_ID}', f'/wishlists/user/{USER_ID}'
])
@pytest.mark.parametrize('query', ['limit=101', 'limit=0', 'limit=-1', 'skip=-1'])
def test_page_size_is_bounded(client, use_db, path, query):
    use_db(make_user())
    assert client.get(f'{path}?{query}', headers=bearer()).status_code == 422

@pytest.mark.parametrize('method, path, field, limit', [
    ('post', '/wishlist/', 'name', limits.ITEM_NAME),
    ('put', f'/wishlist/{USER_ID}', 'description', limits.DESCRIPTION),
    ('post', '/wishlists/', 'title', limits.TITLE),
    ('put', f'/wishlists/{USER_ID}', 'description', limits.DESCRIPTION),
    ('post', '/auth/register', 'username', limits.USERNAME),
    ('put', f'/users/{USER_ID}', 'hat_size', limits.SIZE),
])
def test_text_has_a_maximum_length(client, use_db, method, path, field, limit):
    use_db(make_user())
    form = {'name': 'a', 'title': 'a', 'username': 'a', 'email': 'a@example.com', 'password': PASSWORD}
    response = getattr(client, method)(path, data={**form, field: 'x' * (limit + 1)}, headers=bearer())
    assert response.status_code == 422
    # A sentence, because the site shows it as is
    name = field.replace('_', ' ').capitalize()
    assert response.json()['detail'] == f'{name} should have at most {limit} characters'

# --- speed ---

def test_no_route_runs_on_the_event_loop():
    """They all wait on the database or S3, and there every other request waits too."""
    from routes import contributions, guest_sessions, relationships, users
    modules = [auth_routes, item_routes, wishlist_routes, contributions, guest_sessions, relationships, users]
    endpoints = [route.endpoint for module in modules for route in module.router.routes]
    assert endpoints
    assert [e.__name__ for e in endpoints if inspect.iscoroutinefunction(e)] == []

def test_lists_are_counted_in_one_query():
    ids = [uuid.uuid4() for _ in range(3)]
    db = MagicMock()
    db.query.return_value.filter.return_value.group_by.return_value.all.return_value = [(ids[0], 2), (ids[2], 5)]
    assert wishlist_routes.count_items(db, ids) == {ids[0]: 2, ids[2]: 5}
    assert db.query.call_count == 1
    assert wishlist_routes.count_items(MagicMock(), []) == {}

@pytest.mark.parametrize('last_seen, writes', [
    (timedelta(minutes=5), False), (timedelta(hours=2), True), (None, True)
])
def test_a_guest_visit_is_only_saved_once_an_hour(use_db, last_seen, writes):
    from services.guest_session import resolve_guest_session
    now = datetime.now(timezone.utc)
    session = SimpleNamespace(wishlist_id=USER_ID, last_seen_at=now - last_seen if last_seen else None)
    db = use_db(session)
    assert resolve_guest_session(db, 'token', USER_ID) is session
    assert db.committed is writes
    assert now - session.last_seen_at < timedelta(hours=1)

# --- image sizes and caching ---

class FakeBucket:
    """Just enough S3 to see what is stored and how often it is read."""

    def __init__(self, **objects):
        self.objects = dict(objects)
        self.reads = 0

    def get_object(self, Bucket, Key):
        self.reads += 1
        if Key not in self.objects:
            raise ClientError({'Error': {'Code': 'AccessDenied'}}, 'GetObject')
        content_type, body = self.objects[Key]
        return {'ContentType': content_type, 'Body': io.BytesIO(body)}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[Key] = (ContentType, Body)

    def delete_object(self, Bucket, Key):
        self.objects.pop(Key, None)

def picture(image_format='PNG', size=(1200, 900), mode='RGB', **options) -> bytes:
    buffer = io.BytesIO()
    Image.radial_gradient('L').resize(size).convert(mode).save(buffer, image_format, **options)
    return buffer.getvalue()

@pytest.fixture
def bucket(monkeypatch):
    def install(body, content_type='image/png'):
        fake = FakeBucket()
        fake.objects[IMAGE_KEY] = (content_type, body)
        monkeypatch.setattr(s3_service, 's3_client', fake)
        return fake
    return install

IMAGE_KEY = 'wishlist_images/big.png'
STORED_URL = f'https://test-bucket.s3.amazonaws.com/{IMAGE_KEY}'

def open_image(response):
    return Image.open(io.BytesIO(response.content))

def test_a_small_image_is_made_once_and_deleted_with_the_original(client, use_db, bucket):
    fake = bucket(picture())
    db = use_db(make_user(pfp=STORED_URL))
    path = f'/users/{USER_ID}/profile-image'

    full = client.get(path)
    assert open_image(full).size == (1200, 900)
    small = client.get(f'{path}?size=small')
    assert open_image(small).size == (600, 450)
    assert small.headers['Content-Type'] == 'image/webp'
    assert len(small.content) < len(full.content)
    assert db.closed

    fake.reads = 0
    assert client.get(f'{path}?size=small').content == small.content
    assert fake.reads == 1

    s3_service.delete_file_from_s3(STORED_URL)
    assert fake.objects == {}

def test_a_small_image_keeps_transparency_and_rotation():
    cutout = Image.open(io.BytesIO(picture(mode='RGBA')))
    cutout.paste((0, 0, 0, 0), (0, 0, 300, 900))
    buffer = io.BytesIO()
    cutout.save(buffer, 'PNG')
    clear = Image.open(io.BytesIO(s3_service.shrink_image(buffer.getvalue())))
    assert clear.getpixel((10, 10))[3] == 0
    assert clear.getpixel((500, 200))[3] == 255

    exif = Image.Exif()
    exif[0x0112] = 6  # turned a quarter, as a phone held upright stores it
    turned = Image.open(io.BytesIO(s3_service.shrink_image(picture('JPEG', exif=exif))))
    assert turned.size == (450, 600)

@pytest.mark.parametrize('body, content_type', [
    (picture('GIF'), 'image/gif'), (b'not an image', 'image/png')
], ids=['gif', 'broken'])
def test_what_cannot_be_shrunk_is_sent_as_it_is(client, use_db, bucket, body, content_type):
    bucket(body, content_type)
    use_db(make_user(pfp=STORED_URL))
    response = client.get(f'/users/{USER_ID}/profile-image?size=small')
    assert (response.status_code, response.content) == (200, body)

def test_an_unchanged_profile_picture_is_not_sent_again(client, use_db, bucket):
    fake = bucket(picture())
    path = f'/users/{USER_ID}/profile-image?size=small'
    use_db(make_user(pfp=STORED_URL))
    etag = client.get(path).headers['ETag']

    fake.reads = 0
    again = client.get(path, headers={'If-None-Match': etag})
    assert (again.status_code, again.content, fake.reads) == (304, b'', 0)

    # A new picture has a new stored URL, so the old copy is refused at once
    fake.objects['new.png'] = ('image/png', picture(size=(800, 800)))
    use_db(make_user(pfp='https://test-bucket.s3.amazonaws.com/new.png'))
    assert client.get(path, headers={'If-None-Match': etag}).status_code == 200

def test_a_private_image_is_checked_before_anything_else(client, use_db, bucket):
    bucket(picture())
    use_db(SimpleNamespace(id=USER_ID, image=STORED_URL, wishlist=SimpleNamespace(is_public=True)))
    etag = client.get(f'/wishlist/{USER_ID}/image').headers['ETag']
    use_db(SimpleNamespace(id=USER_ID, image=STORED_URL, wishlist=SimpleNamespace(is_public=False)))
    response = client.get(f'/wishlist/{USER_ID}/image?size=small', headers={'If-None-Match': etag})
    assert response.status_code == 404
