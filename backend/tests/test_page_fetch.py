"""
The limits on fetching a link a user pasted, tested against small local servers
that misbehave on purpose. Only the address lookup is replaced, since the real one
rightly refuses to connect to this machine.
"""

import socket
import threading
import time

import pytest
from fastapi.testclient import TestClient

from main import app
from middleware.auth import get_current_user
from models.base import get_db
from routes import items as item_routes
from services import page_fetch, scraper
from services.rate_limit import limiter

LIMIT = 0.8
# Room for a slow machine, but far below what each server below would take
SLACK = 2.5
TOO_LONG = {'error': 'That page took too long to load.'}
PAGE = b'<html><head><meta property="og:title" content="Blue Mug"></head></html>'

@pytest.fixture
def serve(monkeypatch):
    """Runs handler(connection) for each connection, and sends every link there."""
    stop = threading.Event()
    listeners = []

    def start(handler):
        listener = socket.create_server(('127.0.0.1', 0))
        listeners.append(listener)

        def one(connection):
            with connection:
                try:
                    handler(connection, stop)
                except OSError:
                    pass  # the client hung up, which is the point

        def loop():
            while not stop.is_set():
                try:
                    connection, _ = listener.accept()
                except OSError:
                    return
                threading.Thread(target=one, args=(connection,), daemon=True).start()

        threading.Thread(target=loop, daemon=True).start()
        monkeypatch.setattr(
            page_fetch, 'public_addresses',
            lambda hostname, port: [(socket.AF_INET, listener.getsockname())]
        )

    yield start
    stop.set()
    for listener in listeners:
        listener.close()

def drip(start: bytes):
    def handler(connection, stop):
        connection.recv(65536)
        connection.sendall(start)
        while not stop.wait(0.05):
            connection.sendall(b'x')
    return handler

def silent(connection, stop):
    stop.wait(30)

@pytest.mark.parametrize('url, handler', [
    ('http://shop.example/', silent),
    ('https://shop.example/', silent),  # stuck in the TLS handshake
    ('http://shop.example/', drip(b'HTTP/1.1 200 OK\r\nX-Slow: ')),
    ('http://shop.example/', drip(b'HTTP/1.1 200 OK\r\nContent-Length: 99999\r\n\r\n')),
    ('http://shop.example/', drip(b'HTTP/1.1 200 OK\r\n\r\n' + PAGE)),
], ids=['silent', 'silent-tls', 'slow-headers', 'slow-body', 'slow-body-no-length'])
def test_a_slow_page_is_cut_off(serve, monkeypatch, url, handler):
    monkeypatch.setattr(page_fetch, 'MAX_FETCH_SECONDS', LIMIT)
    serve(handler)

    started = time.monotonic()
    assert scraper.scrape_url(url) == TOO_LONG
    assert time.monotonic() - started < LIMIT + SLACK

def test_redirects_share_one_time_limit(serve, monkeypatch):
    monkeypatch.setattr(page_fetch, 'MAX_FETCH_SECONDS', LIMIT)

    def slow_redirect(connection, stop):
        connection.recv(65536)
        stop.wait(0.5)
        connection.sendall(
            b'HTTP/1.1 302 Found\r\nLocation: /again\r\nContent-Length: 0\r\nConnection: close\r\n\r\n'
        )

    serve(slow_redirect)
    assert scraper.scrape_url('http://shop.example/') == TOO_LONG

def test_an_ordinary_page_still_loads(serve):
    def page(connection, stop):
        connection.recv(65536)
        connection.sendall(b'HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n' + PAGE)

    serve(page)
    assert scraper.scrape_url('http://shop.example/')['name'] == 'Blue Mug'
    assert not [t for t in threading.enumerate() if isinstance(t, threading.Timer) and not t.finished.is_set()]

def test_the_address_is_looked_up_once_and_that_one_is_used(monkeypatch):
    """A name that answers public first and private second never gets a second go."""
    answers = iter(['93.184.216.34', '127.0.0.1', '127.0.0.1'])
    connected = []
    monkeypatch.setattr(
        page_fetch.socket, 'getaddrinfo',
        lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 0, '', (next(answers), 80))]
    )

    def connect(self, address):
        connected.append(address)
        raise ConnectionRefusedError()

    monkeypatch.setattr(page_fetch.socket.socket, 'connect', connect)
    scraper.scrape_url('http://rebind.example/')
    assert connected == [('93.184.216.34', 80)]

def test_a_lookup_does_not_hold_a_database_connection(monkeypatch):
    events = []

    class Db:
        def close(self):
            events.append('closed')

    limiter.reset()
    app.dependency_overrides[get_db] = lambda: Db()
    app.dependency_overrides[get_current_user] = lambda: {'user_id': 'x'}
    monkeypatch.setattr(item_routes, 'scrape_url', lambda url: events.append('fetched') or {'name': 'Mug'})
    try:
        response = TestClient(app).post('/wishlist/scrape-url', json={'url': 'https://shop.example/'})
    finally:
        app.dependency_overrides.clear()
        limiter.reset()

    assert response.status_code == 200
    assert events == ['closed', 'fetched']
