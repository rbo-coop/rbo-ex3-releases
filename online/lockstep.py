"""Experimental (Beta) input-delay lockstep netcode over Cloudflare Worker WS relay."""
import asyncio, json, re, secrets, ssl, struct, sys, threading, time
from pathlib import Path

CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
CODE_RE = re.compile(r'^[A-HJ-NP-Z2-9]{5}$')
TAG_INPUT = 1
TAG_HASH = 2
PKT_INPUT = struct.Struct('<BIBH')   # tag, tick, slot, bits
PKT_HASH = struct.Struct('<BIBI')    # tag, tick, slot, hash32


def random_code():
    return ''.join(secrets.choice(CODE_ALPHABET) for _ in range(5))


def _ssl_contexts():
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


def _default_base():
    try:
        from online.directory import load_config
        cfg = load_config()
        if cfg and cfg[0]:
            return cfg[0].rstrip('/')
    except Exception:
        pass
    return 'https://rbo-ex3-lobby.rbo-coop.workers.dev'


class LockstepSession:
    """Connects one peer (host=slot 0, guest=slot 1/2) to /ws/lockstep/<CODE>."""

    def __init__(self, code, role='host', base=None):
        self.code = str(code or '').strip().upper()
        if not CODE_RE.fullmatch(self.code):
            raise ValueError('Invalid 5-letter room code.')
        self.role = 'host' if role == 'host' else 'guest'
        self.base = (base or _default_base()).rstrip('/')
        ws_base = ('wss://' if self.base.startswith('https://') else 'ws://') + self.base.split('://', 1)[1]
        self.ws_url = f'{ws_base}/ws/lockstep/{self.code}?role={self.role}'

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self.slot = 0 if self.role == 'host' else None
        self.peers = [0] if self.role == 'host' else []
        self.guest_info = {}  # slot -> {job, record_b64, name}
        self.start_msg = None
        self.ready_slots = set()
        self.active_slots = []
        self.delay = 4
        self.inputs = {}      # tick -> {slot: bits}
        self.hashes = {}      # tick -> {slot: hash32}
        self.chat_queue = []  # [(slot, name, text)]
        self.abort_reason = None
        self.error = None

        self.connected = threading.Event()
        self.start_ev = threading.Event()
        self.closed = threading.Event()
        self._stop = threading.Event()
        self._loop = None
        self._ws = None
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name=f'ex3-ls-{self.code}')
        self._thread.start()

    def _run(self):
        try:
            asyncio.run(self._main())
        finally:
            self.closed.set()

    async def _main(self):
        try:
            import aiohttp
        except ImportError as e:
            self.error = f'Missing dependency ({e.name}).'
            return
        self._loop = asyncio.get_running_loop()
        ssl_opts = _ssl_contexts() if self.ws_url.startswith('wss://') else [False]
        timeout = aiohttp.ClientTimeout(total=15, sock_connect=10, sock_read=None)
        print(f'[lockstep] connecting {self.ws_url}', file=sys.stderr, flush=True)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as sess:
                ws_cm = None
                last_exc = None
                for idx, ssl_opt in enumerate(ssl_opts):
                    try:
                        ws_cm = sess.ws_connect(
                            self.ws_url,
                            heartbeat=10,
                            max_msg_size=131072,
                            ssl=ssl_opt,
                        )
                        ws = await ws_cm.__aenter__()
                        break
                    except Exception as e:
                        last_exc = e
                        ws_cm = None
                        now_utc = time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime())
                        print(f'[lockstep] connect (tls#{idx}, utc={now_utc}) failed: {type(e).__name__}: {e}', file=sys.stderr, flush=True)
                        if not isinstance(e, (aiohttp.ClientSSLError, ssl.SSLError)):
                            break
                if ws_cm is None:
                    raise last_exc or RuntimeError('Could not connect to relay.')
                try:
                    self._ws = ws
                    async for msg in ws:
                        if self._stop.is_set():
                            break
                        if msg.type == aiohttp.WSMsgType.BINARY:
                            data = msg.data
                            if len(data) == PKT_INPUT.size and data[0] == TAG_INPUT:
                                _, tick, sl, bits = PKT_INPUT.unpack(data)
                                with self._lock:
                                    self.inputs.setdefault(tick, {})[sl] = bits
                                    self._cond.notify_all()
                            elif len(data) == PKT_HASH.size and data[0] == TAG_HASH:
                                _, tick, sl, h = PKT_HASH.unpack(data)
                                with self._lock:
                                    self.hashes.setdefault(tick, {})[sl] = h
                        elif msg.type == aiohttp.WSMsgType.TEXT:
                            try:
                                obj = json.loads(msg.data)
                            except Exception:
                                continue
                            if not isinstance(obj, dict):
                                continue
                            t = obj.get('type')
                            if t == 'peers':
                                with self._lock:
                                    self.slot = int(obj['slot'])
                                    self.peers = [int(s) for s in obj.get('slots', [])]
                                print(f'[lockstep] peers slot={self.slot} slots={self.peers}', file=sys.stderr, flush=True)
                                self.connected.set()
                            elif t == 'join_info':
                                sl = obj.get('slot')
                                if sl in (1, 2):
                                    with self._lock:
                                        self.guest_info[int(sl)] = obj
                            elif t == 'start':
                                with self._lock:
                                    self.start_msg = obj
                                self.start_ev.set()
                            elif t == 'ready':
                                sl = obj.get('slot')
                                if sl is not None:
                                    with self._lock:
                                        self.ready_slots.add(int(sl))
                            elif t == 'chat':
                                txt = ' '.join(str(obj.get('text') or '').split())[:160]
                                if txt:
                                    with self._lock:
                                        self.chat_queue.append((int(obj.get('slot', 0)), str(obj.get('name') or '')[:16], txt))
                            elif t == 'abort':
                                with self._lock:
                                    self.abort_reason = str(obj.get('reason') or 'Peer left.')
                                    self._cond.notify_all()
                                self._stop.set()
                                break
                        elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                            break
                finally:
                    await ws_cm.__aexit__(None, None, None)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            if not self._stop.is_set():
                print(f'[lockstep] error: {type(e).__name__}: {e}', file=sys.stderr, flush=True)
                self.error = f'Relay error: {e}'[:140]
        finally:
            ws = self._ws
            if ws and not ws.closed:
                try:
                    await ws.close()
                except Exception:
                    pass
            self._ws = None
            self.closed.set()
            with self._lock:
                self._cond.notify_all()

    def _send_json(self, obj):
        lp, ws = self._loop, self._ws
        if lp and ws and not ws.closed and not lp.is_closed():
            asyncio.run_coroutine_threadsafe(ws.send_str(json.dumps(obj)), lp)

    def _send_bytes(self, data):
        lp, ws = self._loop, self._ws
        if lp and ws and not ws.closed and not lp.is_closed():
            asyncio.run_coroutine_threadsafe(ws.send_bytes(data), lp)

    def send_join_info(self, job, record_b64, name=''):
        self._send_json({
            'type': 'join_info',
            'slot': self.slot,
            'job': int(job),
            'record': record_b64,
            'name': str(name or '')[:16],
        })

    def send_start(self, stage, mode, jobs, records_b64, slots, delay=4, seed=0x52424f33):
        self._send_json({
            'type': 'start',
            'stage': int(stage),
            'mode': int(mode),
            'jobs': [int(j) for j in jobs],
            'records': list(records_b64),
            'slots': [int(s) for s in slots],
            'delay': int(delay),
            'seed': int(seed) & 0xffffffff,
        })

    def send_ready(self):
        with self._lock:
            if self.slot is not None:
                self.ready_slots.add(self.slot)
        self._send_json({'type': 'ready', 'slot': self.slot})

    def send_abort(self, reason='Peer left.'):
        self._send_json({'type': 'abort', 'reason': str(reason)[:80]})

    def send_chat(self, name, text):
        txt = ' '.join(str(text or '').split())[:160]
        if txt:
            self._send_json({'type': 'chat', 'slot': self.slot or 0, 'name': str(name or '')[:16], 'text': txt})

    def pop_chats(self):
        with self._lock:
            if not self.chat_queue:
                return ()
            out = tuple(self.chat_queue)
            self.chat_queue.clear()
            return out

    def begin_stage(self, delay, slots):
        with self._lock:
            self.delay = max(1, min(16, int(delay)))
            self.active_slots = sorted(int(s) for s in slots)
            self.inputs.clear()
            self.hashes.clear()
            for t in range(self.delay):
                self.inputs[t] = {s: 0 for s in self.active_slots}

    def exchange(self, tick, my_bits, poll_fn=None, timeout=5.0):
        """Send input for tick+delay, wait for all active slots' inputs for tick."""
        sl = self.slot
        bits = int(my_bits) & 0xffff
        target = tick + self.delay
        with self._lock:
            self.inputs.setdefault(target, {})[sl] = bits
        self._send_bytes(PKT_INPUT.pack(TAG_INPUT, target, sl, bits))
        deadline = time.monotonic() + timeout
        with self._lock:
            while True:
                if self.abort_reason:
                    raise RuntimeError(self.abort_reason)
                if self.error:
                    raise RuntimeError(self.error)
                if self.closed.is_set():
                    raise RuntimeError('Disconnected from relay.')
                frame = self.inputs.get(tick)
                if frame is not None and all(s in frame for s in self.active_slots):
                    return self.inputs.pop(tick)
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise RuntimeError('Timed out waiting for peer input.')
                self._cond.wait(timeout=min(0.05, rem))
                if poll_fn is not None and poll_fn() is False:
                    self.send_abort('Peer left.')
                    raise RuntimeError('Cancelled.')

    def send_hash(self, tick, h):
        sl = self.slot
        hv = int(h) & 0xffffffff
        with self._lock:
            self.hashes.setdefault(tick, {})[sl] = hv
        self._send_bytes(PKT_HASH.pack(TAG_HASH, tick, sl, hv))

    def check_hash(self, tick, h):
        hv = int(h) & 0xffffffff
        with self._lock:
            row = self.hashes.pop(tick, None)
        if not row:
            return True
        return all(v == hv for v in row.values())

    def close(self):
        self._stop.set()
        lp, ws = self._loop, self._ws
        if lp and ws and not ws.closed and not lp.is_closed():
            try:
                asyncio.run_coroutine_threadsafe(ws.close(), lp)
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(1.5)
