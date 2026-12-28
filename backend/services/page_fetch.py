import ipaddress
import socket
import threading
import time
from typing import Dict, List, Tuple
from urllib.parse import urljoin, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError

# Redirects are followed by hand so every hop gets the checks below.
MAX_REDIRECTS = 5
# Product pages are big, but not this big. Stops a link to a huge file being
# read into memory.
MAX_PAGE_BYTES = 5 * 1024 * 1024
# For the whole lookup, redirects included. The timeouts requests has apply to
# each read, so a server sending one byte at a time could hold a worker thread
# for as long as it liked.
MAX_FETCH_SECONDS = 20
# For one address. A name can have several, and a dead one should leave time for
# the next.
CONNECT_SECONDS = 5

class Deadline:
    """
    Cuts every connection it is watching once the time is up. Shutting the socket
    down is what wakes a thread that is blocked reading from it.
    """

    def __init__(self, seconds: float):
        self._ends_at = time.monotonic() + seconds
        self._lock = threading.Lock()
        self._sockets: List[socket.socket] = []
        self._timer = threading.Timer(seconds, self._cut)
        self._timer.daemon = True

    def __enter__(self) -> 'Deadline':
        self._timer.start()
        return self

    def __exit__(self, *_) -> None:
        self._timer.cancel()
        with self._lock:
            for sock in self._sockets:
                sock.close()
            self._sockets.clear()

    def remaining(self) -> float:
        return self._ends_at - time.monotonic()

    def check(self) -> None:
        if self.remaining() <= 0:
            raise requests.exceptions.Timeout('page took too long')

    def watch(self, sock: socket.socket) -> None:
        # A duplicate, because starting TLS takes the original object apart. Both
        # refer to the same connection, so shutting one down ends the other.
        with self._lock:
            self._sockets.append(sock.dup())
        if self.remaining() <= 0:
            self._cut()

    def _cut(self) -> None:
        with self._lock:
            for sock in self._sockets:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass  # already closed

def public_addresses(hostname: str, port: int) -> List[Tuple[int, tuple]]:
    """
    Where to connect for this name, as (family, address) pairs.

    The server fetches whatever link a user pastes, so a link must not be able to
    point it at itself, the host's metadata service or anything else on a private
    network. Every address the name resolves to has to be public.
    """
    try:
        found = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise ValueError('unknown host')

    if not found or not all(ipaddress.ip_address(info[4][0]).is_global for info in found):
        raise ValueError('not a public address')

    return [(info[0], info[4]) for info in found]

def _guarded_pools(deadline: Deadline) -> Dict[str, type]:
    """
    urllib3's connection pools, connecting only to addresses that were checked.
    Checking and connecting use the same lookup, so a name cannot answer with a
    public address for the check and a private one for the connection.
    """
    class Guarded:
        def _new_conn(self) -> socket.socket:
            error = None
            for family, address in public_addresses(self._dns_host, self.port):
                deadline.check()
                sock = socket.socket(family, socket.SOCK_STREAM)
                try:
                    sock.settimeout(min(CONNECT_SECONDS, deadline.remaining()))
                    sock.connect(address)
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    deadline.watch(sock)
                    return sock
                except OSError as e:
                    error = e
                    sock.close()

            if isinstance(error, TimeoutError):
                raise ConnectTimeoutError(self, 'connect timed out') from error
            raise NewConnectionError(self, f'could not connect: {error}') from error

    class GuardedHTTP(Guarded, HTTPConnection):
        pass

    class GuardedHTTPS(Guarded, HTTPSConnection):
        pass

    class HTTPPool(HTTPConnectionPool):
        ConnectionCls = GuardedHTTP

    class HTTPSPool(HTTPSConnectionPool):
        ConnectionCls = GuardedHTTPS

    return {'http': HTTPPool, 'https': HTTPSPool}

def _guarded_session(deadline: Deadline) -> requests.Session:
    adapter = HTTPAdapter()
    adapter.poolmanager.pool_classes_by_scheme = _guarded_pools(deadline)

    session = requests.Session()
    # A proxy from the environment would connect on our behalf, past the checks
    session.trust_env = False
    session.mount('http://', adapter)
    session.mount('https://', adapter)
    return session

def _check_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname:
        raise ValueError('not a web address')
    if parsed.port not in (None, 80, 443):
        raise ValueError('unusual port')

def fetch_page(url: str, headers: dict) -> requests.Response:
    """
    GET a page whose link came from a user: public addresses only on every hop, a
    capped size and a capped total time. Raises ValueError for a link that is
    refused, requests' Timeout when time runs out, and its other errors as usual.
    """
    with Deadline(MAX_FETCH_SECONDS) as deadline, _guarded_session(deadline) as session:
        try:
            return _follow(session, url, headers, deadline)
        except requests.exceptions.HTTPError:
            raise  # the page did answer
        except requests.exceptions.RequestException:
            # A cut connection looks like a network error; say what really happened
            deadline.check()
            raise

def _follow(
    session: requests.Session, url: str, headers: dict, deadline: Deadline
) -> requests.Response:
    for _ in range(MAX_REDIRECTS + 1):
        deadline.check()
        _check_url(url)
        # Not every system wakes a silent read when its connection is cut, so no
        # single read may outlast the deadline either.
        read_seconds = max(0.01, min(15, deadline.remaining()))
        response = session.get(
            url, headers=headers, timeout=read_seconds, allow_redirects=False, stream=True
        )

        if response.is_redirect:
            url = urljoin(url, response.headers['location'])
            response.close()
            continue

        response.raise_for_status()

        content = b''
        for chunk in response.iter_content(64 * 1024):
            content += chunk
            if len(content) > MAX_PAGE_BYTES:
                response.close()
                raise ValueError('page too large')

        # A page without a length just looks finished when it is cut off
        deadline.check()
        response._content = content
        return response

    raise ValueError('too many redirects')
