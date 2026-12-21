"""Optional Cloudflare Worker lobby directory client (register, heartbeat, list, join)."""
import atexit, http.client, json, re, ssl, sys, threading, time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

PINGGY_RE = re.compile(r'^https://[a-z0-9-]+\.(?:free\.pinggy\.net|trycloudflare\.com)/\?room=[A-Za-z0-9_-]{24}$')
PROXY_RE = re.compile(r'^/r/[A-HJ-NP-Z2-9]{5}/\?room=[A-Za-z0-9_-]{24}$')
CODE_RE = re.compile(r'^[A-HJ-NP-Z2-9]{5}$')
UA = 'rbo-ex3/1.5'
DEFAULT_URL = 'https://rbo-ex3-lobby.rbo-coop.workers.dev'
CONFIG_PATH = Path('online/lobby.json')


def load_config():
    if CONFIG_PATH.is_file():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
            url = str(data.get('url', '')).strip().rstrip('/')
            if url.startswith('https://'):
                return url, str(data.get('key', '')).strip()
        except Exception:
            pass
    return (DEFAULT_URL, '') if DEFAULT_URL else None


def configured():
    return load_config() is not None


def _ssl_contexts():
    """Return strict TLS contexts: OS store, bundled clean roots, then certifi."""
    ctxs = [ssl.create_default_context()]
    bundled = Path(__file__).with_name('cacert.pem')
    if bundled.is_file():
        ctxs.append(ssl.create_default_context(cafile=str(bundled)))
    try:
        import certifi
        ctxs.append(ssl.create_default_context(cafile=certifi.where()))
    except Exception:
        pass
    return ctxs


def _req(method, url, payload=None, headers=None, timeout=12):
    hdrs = {'User-Agent': UA}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode('utf-8')
        hdrs['Content-Type'] = 'application/json'
    if headers:
        hdrs.update(headers)
    last_err = None
    for idx, ctx in enumerate(_ssl_contexts()):
        req = Request(url, data=data, headers=hdrs, method=method)
        try:
            with urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.status, json.loads(resp.read().decode('utf-8'))
        except HTTPError as e:
            try:
                body = json.loads(e.read().decode('utf-8', 'replace'))
            except Exception:
                body = {}
            return e.code, body
        except (URLError, TimeoutError, OSError, ValueError) as e:
            last_err = e
            reason = getattr(e, 'reason', e)
            now_utc = time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime())
            print(f'[lobby] {method} {url} (tls#{idx}, utc={now_utc}) failed: {type(reason).__name__}: {reason}', file=sys.stderr, flush=True)
            if not isinstance(reason, ssl.SSLError):
                break
    reason = getattr(last_err, 'reason', last_err)
    return 0, {'error': f'Could not reach lobby server ({reason}).'}


_edge_cache = (0, 0.0)


def measure_edge_ms(timeout=2.0):
    """Measure warm RTT (ms) to the nearest lobby edge PoP (reusing one TLS connection)."""
    global _edge_cache
    now = time.monotonic()
    if _edge_cache[0] > 0 and now - _edge_cache[1] < 30.0:
        return _edge_cache[0]
    cfg = load_config()
    if not cfg:
        return 0
    base, _ = cfg
    parsed = urlparse(base)
    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == 'https' else 80)
    if not host:
        return 0
    for ctx in _ssl_contexts():
        conn = None
        try:
            conn = (http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
                    if parsed.scheme == 'https' else http.client.HTTPConnection(host, port, timeout=timeout))
            # Warm TLS/TCP handshake first, then measure two clean RTT samples.
            conn.request('GET', '/api/edge-ping', headers={'User-Agent': UA, 'Connection': 'keep-alive'})
            conn.getresponse().read()
            best = 0
            for _ in range(2):
                t0 = time.monotonic()
                conn.request('GET', '/api/edge-ping', headers={'User-Agent': UA, 'Connection': 'keep-alive'})
                resp = conn.getresponse()
                resp.read()
                if resp.status in (200, 204):
                    ms = max(1, int(round((time.monotonic() - t0) * 1000)))
                    if not best or ms < best:
                        best = ms
            if best > 0:
                _edge_cache = (best, time.monotonic())
                return best
            return 0
        except ssl.SSLError:
            continue
        except Exception:
            return 0
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    return 0


def list_rooms():
    cfg = load_config()
    if not cfg:
        raise ValueError('No lobby server configured (online/lobby.json).')
    base, _ = cfg
    edge_ms = measure_edge_ms()
    qs = f'?edgeMs={edge_ms}' if edge_ms > 0 else ''
    status, data = _req('GET', f'{base}/api/rooms{qs}')
    if status != 200 or not isinstance(data.get('rooms'), list):
        raise ValueError(data.get('error') or 'Could not load lobbies.')
    return data['rooms']


def ping_room(code, timeout=2.5):
    """Measure end-to-end RTT (ms) to a room via /r/<CODE>/ping, or None if unreachable."""
    cfg = load_config()
    if not cfg:
        return None
    code = str(code or '').strip().upper()
    if not CODE_RE.fullmatch(code):
        return None
    base, _ = cfg
    url = f'{base}/r/{code}/ping'
    for ctx in _ssl_contexts():
        req = Request(url, headers={'User-Agent': UA}, method='GET')
        t0 = time.monotonic()
        try:
            with urlopen(req, timeout=timeout, context=ctx) as resp:
                resp.read(16)
                if resp.status in (200, 204):
                    return max(1, int(round((time.monotonic() - t0) * 1000)))
                return None
        except HTTPError as e:
            if e.code == 404:
                return max(1, int(round((time.monotonic() - t0) * 1000)))
            return None
        except (URLError, TimeoutError, OSError) as e:
            reason = getattr(e, 'reason', e)
            if isinstance(reason, ssl.SSLError):
                continue
            return None
    return None


def join_room(code, password=''):
    cfg = load_config()
    if not cfg:
        raise ValueError('No lobby server configured (online/lobby.json).')
    code = str(code or '').strip().upper()
    if not CODE_RE.fullmatch(code):
        raise ValueError('Invalid room code.')
    base, _ = cfg
    status, data = _req('POST', f'{base}/api/join', {'code': code, 'password': str(password or '')[:32]})
    if status != 200:
        raise ValueError(data.get('error') or 'Could not join room.')
    url = str(data.get('url', '')).strip()
    if PROXY_RE.fullmatch(url):
        return f'{base}{url}'
    if not PINGGY_RE.fullmatch(url):
        raise ValueError('Invalid room link returned.')
    return url


class Listing:
    def __init__(self, room, invite_url):
        self.room = room
        self.invite_url = invite_url
        self.base = ''
        self.key = ''
        self.code = ''
        self.secret = ''
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._thread = None

    def start(self, name='', password='', is_public=True):
        cfg = load_config()
        if not cfg:
            return ''
        self.base, self.key = cfg
        hdrs = {'X-Lobby-Key': self.key} if self.key else {}
        host_edge = measure_edge_ms()
        payload = {
            'name': (name or 'EX3 Room')[:24],
            'url': self.invite_url,
            'password': (password or '')[:32],
            'isPublic': bool(is_public),
            'phase': self.room.phase or 'Waiting',
            'players': self._player_count(),
            'hostEdgeMs': host_edge,
        }
        status, data = _req('POST', f'{self.base}/api/rooms', payload, headers=hdrs)
        if status not in (200, 201):
            print('Lobby register failed:', data.get('error', status), flush=True)
            return ''
        code = str(data.get('code', ''))
        secret = str(data.get('hostSecret', ''))
        if not CODE_RE.fullmatch(code) or not secret:
            return ''
        self.code, self.secret = code, secret
        self.room.code = code
        self.room.room_name = payload['name']
        self.room.is_public = bool(is_public)
        self.room.has_password = bool(password)
        self.room.on_bump = self.notify
        atexit.register(self.stop)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return code

    def _player_count(self):
        return 1 + sum(1 for s in self.room.seats if s.pc)

    def notify(self):
        self._wake.set()

    def _loop(self):
        last_sent = time.monotonic()
        while not self._stop.is_set():
            woke = self._wake.wait(timeout=15)
            self._wake.clear()
            if self._stop.is_set():
                break
            now = time.monotonic()
            if woke and now - last_sent < 0.8:
                self._stop.wait(0.8 - (now - last_sent))
                if self._stop.is_set():
                    break
            with self._lock:
                if not self.code or not self.secret:
                    break
                payload = {
                    'players': self._player_count(),
                    'phase': self.room.phase or 'Waiting',
                    'locked': bool(self.room.join_locked or self.room.locked),
                    'isPublic': bool(self.room.is_public),
                }
                _req('PATCH', f'{self.base}/api/rooms/{self.code}', payload,
                     headers={'Authorization': f'Bearer {self.secret}'}, timeout=5)
                last_sent = time.monotonic()

    def stop(self):
        if self._stop.is_set():
            return
        self._stop.set()
        self._wake.set()
        with self._lock:
            code, secret, base = self.code, self.secret, self.base
            self.code = self.secret = ''
        if code and secret and base:
            _req('DELETE', f'{base}/api/rooms/{code}',
                 headers={'Authorization': f'Bearer {secret}'}, timeout=1.5)
