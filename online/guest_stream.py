"""Native in-game WebSocket stream guest client for RBO EX3."""
import asyncio, base64, ctypes as c, io, json, os, re, secrets, socket, ssl, sys, tempfile, threading, time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from online.protocol.pad import BUTTONS, EDGE, HEADER, U32, newer

_WORK_DIR = Path(os.getenv('EX3_WORK_DIR', '').strip()) if os.getenv('EX3_WORK_DIR', '').strip() else Path('work')
PROFILE_KEY_PATH = _WORK_DIR / 'lan' / 'profile.key'


def load_or_create_key():
    if PROFILE_KEY_PATH.is_file():
        val = PROFILE_KEY_PATH.read_text(encoding='utf-8').strip().lower()
        if re.fullmatch(r'[0-9a-f]{48}', val):
            return val
    val = secrets.token_hex(24)
    PROFILE_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_KEY_PATH.write_text(val + '\n', encoding='utf-8')
    try:
        os.chmod(PROFILE_KEY_PATH, 0o600)
    except OSError:
        pass
    return val


def parse_room_url(url):
    p = urlparse(str(url or '').strip())
    if p.scheme not in ('http', 'https') or not p.netloc:
        raise ValueError('Invalid room URL.')
    origin = f'{p.scheme}://{p.netloc}'
    path = (p.path or '/').rstrip('/')
    base = origin + path
    qs = parse_qs(p.query)
    token = (qs.get('room') or [''])[0]
    return base, origin, token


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


def _toast(window, msg):
    fn = getattr(window, 'showToast', None)
    if fn and msg:
        try:
            fn(str(msg)[:240].encode('utf-8', 'replace'))
        except Exception:
            pass


def _push_chat(window, slot, name, text):
    fn = getattr(window, 'pushChat', None)
    if not fn:
        return
    try:
        line = f'P{slot} {name}: {text}' if (slot and name) else (f'{name}: {text}' if name else str(text))
        fn(line[:240].encode('utf-8', 'replace'))
    except Exception:
        pass


def _frame_to_bgra(frame):
    scale = 2 if frame.width >= 1280 and frame.height >= 960 else 1
    w, h = 640 * scale, 480 * scale
    bgra = frame.reformat(width=w, height=h, format='bgra')
    plane = bgra.planes[0]
    raw = bytes(plane)
    ls = plane.line_size
    if ls != w * 4:
        raw = b''.join(raw[y * ls:y * ls + w * 4] for y in range(h))
    return raw, scale


def run_stream_guest(url, window, job, slot=1, name='PLAYER', pin='', local_save_path=None, upload_save_path=None):
    """Connect to a host room over WebSocket /stream inside the native window.

    Returns 'left' on Esc exit, 'quit' if window closed, or an error string.
    """
    try:
        import aiohttp
        import av
    except ImportError as e:
        return f'Missing dependency ({e.name}); use Browser.'

    try:
        base, origin, token = parse_room_url(url)
    except ValueError as e:
        return str(e)

    auth = token or str(pin or '')
    owner = load_or_create_key()
    clean_name = re.sub(r'[^A-Za-z0-9]', '', str(name or ''))[:7] or 'PLAYER'
    ws_base = ('wss://' if base.startswith('https://') else 'ws://') + base.split('://', 1)[1]

    stop_cue = getattr(window, 'stopCue', None)
    if stop_cue:
        try:
            stop_cue(-1)
            stop_cue(-2)
        except Exception:
            pass

    push_pcm = getattr(window, 'pushStreamPCM', None)
    if push_pcm:
        try:
            push_pcm.argtypes = [c.c_void_p, c.c_int]
        except Exception:
            pass

    state_lock = threading.Lock()
    state = {
        'epoch': 0,
        'active': False,
        'ack': 0,
        'slot': 0,
        'phase': 'Connecting...',
        'notice': '',
    }
    latest = [None, 1, 0]  # [bytes, scale, seq]
    error_box = [None]
    stop_ev = threading.Event()
    closed_ev = threading.Event()
    connected_ev = threading.Event()
    frame_ev = threading.Event()
    loop_box = [None]
    ws_box = [None]
    build_menus = ('Lobby', 'Tavern', 'Stage map', 'Arena list')
    build_buttons = (1, 2, 4, 8, 16, 32, 128, 512, 1024, 2048, 65536)
    build = {
        'open': False,
        'busy': False,
        'rev': None,
        'img': None,
        'seq': 0,
        'queue': [],
    }
    session_box = [None, None, None]  # [aiohttp_sess, session_id, chosen_ssl]

    def _decode_png_bgra(b64_str):
        import av
        raw_png = base64.b64decode(b64_str.encode('ascii'))
        with av.open(io.BytesIO(raw_png), format='png_pipe') as container:
            frame = next(container.decode(video=0))
            return _frame_to_bgra(frame)[0]

    async def _build_send(keys_list, rev):
        sess, sid, ssl_opt = session_box
        if not sess or not sid:
            with state_lock:
                build['open'] = False
                build['busy'] = False
            return
        hdrs = {'Origin': origin, 'Authorization': auth, 'Session': sid}
        if 'pinggy' in origin or 'workers.dev' in origin:
            hdrs['X-Pinggy-No-Screen'] = '1'
        body = {'keys': keys_list}
        if rev is not None:
            body['revision'] = rev
        try:
            async with sess.post(f'{base}/build', json=body, headers=hdrs, ssl=ssl_opt, timeout=8) as resp:
                if resp.status != 200:
                    txt = (await resp.text()).strip()[:120]
                    _toast(window, txt or 'Check Status unavailable')
                    with state_lock:
                        build['open'] = False
                        build['busy'] = False
                        build['rev'] = None
                        build['queue'].clear()
                    return
                res = await resp.json()
        except Exception as e:
            _toast(window, f'Build error: {e}'[:120])
            with state_lock:
                build['open'] = False
                build['busy'] = False
                build['rev'] = None
                build['queue'].clear()
            return
        if res.get('action'):
            act = res['action']
            if act == 'save':
                _toast(window, 'Character saved!')
            with state_lock:
                build['open'] = False
                build['busy'] = False
                build['rev'] = None
                build['queue'].clear()
            return
        img_b64 = res.get('image')
        bgra = None
        if img_b64:
            try:
                bgra = _decode_png_bgra(img_b64)
            except Exception as e:
                print(f'[stream] build PNG decode failed: {e}', file=sys.stderr, flush=True)
        next_keys = None
        next_rev = res.get('revision')
        with state_lock:
            build['rev'] = next_rev
            if bgra is not None:
                build['img'] = bgra
                build['seq'] += 1
            if build['open'] and build['queue']:
                next_keys = build['queue'][:32]
                build['queue'] = build['queue'][32:]
            else:
                build['busy'] = False
        if next_keys:
            await _build_send(next_keys, next_rev)

    def _trigger_build(keys_list):
        lp = loop_box[0]
        if not lp or lp.is_closed():
            return
        with state_lock:
            if not build['open']:
                build['open'] = True
                build['busy'] = True
                build['rev'] = None
                build['queue'].clear()
                send_now = []
                rev_now = None
            elif build['busy']:
                build['queue'].extend(keys_list)
                return
            else:
                build['busy'] = True
                send_now = list(keys_list)
                rev_now = build['rev']
        asyncio.run_coroutine_threadsafe(_build_send(send_now, rev_now), lp)

    def send_text(msg):
        lp = loop_box[0]
        ws = ws_box[0]
        if lp and ws and not ws.closed and not lp.is_closed():
            asyncio.run_coroutine_threadsafe(ws.send_str(msg), lp)

    def send_bytes(data):
        lp = loop_box[0]
        ws = ws_box[0]
        if lp and ws and not ws.closed and not lp.is_closed():
            asyncio.run_coroutine_threadsafe(ws.send_bytes(data), lp)

    async def _net_main():
        loop_box[0] = asyncio.get_running_loop()
        ssl_opts = _ssl_contexts() if base.startswith('https://') else [False]
        timeout = aiohttp.ClientTimeout(total=15, sock_connect=10, sock_read=None)
        headers = {'Origin': origin, 'Authorization': auth}
        if 'pinggy' in origin or 'workers.dev' in origin:
            headers['X-Pinggy-No-Screen'] = '1'
        payload = {
            'owner': owner,
            'job': int(job),
            'slot': int(slot),
            'name': clean_name,
            'transport': 'ws',
            'codec': 'h264',
        }
        save_dest = Path(local_save_path) if local_save_path else None
        save_src = Path(upload_save_path) if upload_save_path else save_dest
        if save_src and save_src.is_file():
            try:
                raw_sv = save_src.read_bytes()
                if len(raw_sv) == 0x66c:
                    payload['save_b64'] = base64.b64encode(raw_sv).decode('ascii')
                    print(f'[stream] uploading local save {save_src}', file=sys.stderr, flush=True)
            except OSError as e:
                print(f'[stream] could not read local save: {e}', file=sys.stderr, flush=True)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as sess:
                chosen_ssl = ssl_opts[0]
                info = None
                last_exc = None
                for idx, ssl_opt in enumerate(ssl_opts):
                    try:
                        async with sess.post(f'{base}/offer', json=payload, headers=headers, ssl=ssl_opt) as resp:
                            if resp.status != 200:
                                txt = (await resp.text()).strip()[:140]
                                error_box[0] = txt or f'Room rejected ({resp.status}).'
                                return
                            info = await resp.json()
                            chosen_ssl = ssl_opt
                            break
                    except Exception as e:
                        last_exc = e
                        now_utc = time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime())
                        print(f'[stream] offer (tls#{idx}, utc={now_utc}) failed: {type(e).__name__}: {e}', file=sys.stderr, flush=True)
                        if not isinstance(e, (aiohttp.ClientSSLError, ssl.SSLError)):
                            raise
                if info is None:
                    raise last_exc or RuntimeError('Could not reach room.')
                ticket = info.get('ticket')
                session_box[0] = sess
                session_box[1] = info.get('session')
                session_box[2] = chosen_ssl
                if not ticket:
                    error_box[0] = 'Host did not return stream ticket.'
                    return
                ws_hdrs = {'Origin': origin}
                async with sess.ws_connect(
                    f'{ws_base}/stream',
                    protocols=[ticket],
                    headers=ws_hdrs,
                    heartbeat=10,
                    max_msg_size=4 * 1024 * 1024,
                    ssl=chosen_ssl,
                ) as ws:
                    try:
                        tr = getattr(getattr(ws, '_response', None), 'connection', None)
                        tr = getattr(tr, 'transport', None)
                        sock = tr.get_extra_info('socket') if tr else None
                        if sock is not None:
                            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    except Exception:
                        pass
                    ws_box[0] = ws
                    connected_ev.set()
                    await ws.send_str('ready')
                    await ws.send_str('ready:1')
                    decoders = {}
                    got_key = {}
                    def _get_dec(cname):
                        d = decoders.get(cname)
                        if d is None:
                            d = av.CodecContext.create(cname, 'r')
                            d.thread_type = 'SLICE'
                            try:
                                d.flags |= av.codec.context.Flags.LOW_DELAY
                            except Exception:
                                pass
                            d.open()
                            decoders[cname] = d
                        return d
                    async for msg in ws:
                        if stop_ev.is_set():
                            break
                        if msg.type == aiohttp.WSMsgType.BINARY:
                            data = msg.data
                            if not data:
                                continue
                            kind = data[0]
                            if kind == 2:
                                if push_pcm and len(data) > 2:
                                    pcm = data[1:883]
                                    cnt = len(pcm) // 2
                                    if cnt > 0:
                                        push_pcm(pcm, cnt)
                            elif kind in (0, 1, 3, 4):
                                cname = 'h264' if kind in (3, 4) else 'libvpx'
                                is_key = kind in (1, 4)
                                if is_key:
                                    got_key[cname] = True
                                elif not got_key.get(cname):
                                    continue
                                try:
                                    pkt = av.Packet(data[1:])
                                    pkt.is_keyframe = is_key
                                    for frame in _get_dec(cname).decode(pkt):
                                        raw, sc = _frame_to_bgra(frame)
                                        with state_lock:
                                            latest[0] = raw
                                            latest[1] = sc
                                            latest[2] += 1
                                        frame_ev.set()
                                except Exception:
                                    got_key[cname] = False
                        elif msg.type == aiohttp.WSMsgType.TEXT:
                            try:
                                obj = json.loads(msg.data)
                            except Exception:
                                continue
                            if isinstance(obj, list) and len(obj) >= 6:
                                with state_lock:
                                    state['epoch'] = int(obj[0] or 0)
                                    state['active'] = bool(obj[1])
                                    state['ack'] = int(obj[2] or 0)
                                    state['slot'] = int(obj[3] or 0)
                                    state['phase'] = str(obj[4] or '')
                                    state['notice'] = str(obj[5] or '')
                            elif isinstance(obj, dict) and 'chat' in obj:
                                ch = obj['chat']
                                if isinstance(ch, list) and len(ch) >= 3:
                                    _push_chat(window, ch[0], ch[1], ch[2])
                            elif isinstance(obj, dict) and isinstance(obj.get('save'), str) and save_dest is not None:
                                try:
                                    blob = base64.b64decode(obj['save'].encode('ascii'), validate=True)
                                    if len(blob) == 0x66c:
                                        save_dest.parent.mkdir(parents=True, exist_ok=True)
                                        tmp_s = None
                                        try:
                                            with tempfile.NamedTemporaryFile(dir=save_dest.parent, delete=False) as out:
                                                tmp_s = Path(out.name)
                                                out.write(blob)
                                                out.flush()
                                            os.replace(tmp_s, save_dest)
                                        finally:
                                            if tmp_s:
                                                tmp_s.unlink(missing_ok=True)
                                        print(f'[stream] synced local save {save_dest}', file=sys.stderr, flush=True)
                                except Exception as e:
                                    print(f'[stream] save sync failed: {e}', file=sys.stderr, flush=True)
                        elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                            break
        except asyncio.CancelledError:
            pass
        except Exception as e:
            if not stop_ev.is_set():
                print(f'[stream] error: {type(e).__name__}: {e}', file=sys.stderr, flush=True)
                error_box[0] = f'Stream error: {e}'[:140]
        finally:
            ws = ws_box[0]
            if ws and not ws.closed:
                try:
                    await ws.close()
                except Exception:
                    pass
            ws_box[0] = None
            closed_ev.set()

    def _run_thread():
        try:
            asyncio.run(_net_main())
        finally:
            closed_ev.set()

    th = threading.Thread(target=_run_thread, daemon=True, name='ex3-stream-guest')
    th.start()

    blank = bytearray(640 * 480 * 4)
    for i in range(0, len(blank), 4):
        blank[i] = 26
        blank[i + 1] = 17
        blank[i + 2] = 20
        blank[i + 3] = 255
    blank_buf = (c.c_char * len(blank)).from_buffer(blank)

    pop_chat = getattr(window, 'popChat', None)
    chat_buf = c.create_string_buffer(256) if pop_chat else None

    window.caption(b'Connecting to room...   |   Esc twice to leave')
    last_caption = ''
    last_frame_seq = 0
    prev_key = 0x3ffff
    prev_focused = True
    prev_held = 0
    seq = 0
    eid = 0
    edges = []
    last_epoch = 0
    last_esc = 0.0
    was_in_build_menu = False
    spec_pill_cache = {}

    def _get_spec_pill(scale):
        if scale in spec_pill_cache:
            return spec_pill_cache[scale]
        try:
            src_dir = str(Path(__file__).resolve().parent.parent / 'outputs' / 'Native Source')
            if src_dir not in sys.path:
                sys.path.insert(0, src_dir)
            from ex3ui.hud import render_skill_pill
            lw, lh, tw, th, bgra = render_skill_pill('Press V  -  Status / Spec')
            # render_skill_pill returns 2x crisp pixels; use directly for scale=2 or downsample 2x for scale=1
            if scale == 2:
                spec_pill_cache[2] = (tw, th, bgra)
                return spec_pill_cache[2]
            dw, dh = tw // 2, th // 2
            out = bytearray(dw * dh * 4)
            for y in range(dh):
                for x in range(dw):
                    si = ((y * 2) * tw + (x * 2)) * 4
                    di = (y * dw + x) * 4
                    out[di:di + 4] = bgra[si:si + 4]
            spec_pill_cache[1] = (dw, dh, bytes(out))
            return spec_pill_cache[1]
        except Exception:
            spec_pill_cache[scale] = None
            return None

    def _overlay_spec_pill(raw_bytes, scale):
        pill = _get_spec_pill(scale)
        if not pill:
            return raw_bytes
        pw, ph, pdata = pill
        fw, fh = 640 * scale, 480 * scale
        ox = (fw - pw) // 2
        oy = fh - ph - (14 * scale)
        buf = bytearray(raw_bytes)
        for y in range(ph):
            dy = oy + y
            if dy < 0 or dy >= fh:
                continue
            for x in range(pw):
                si = (y * pw + x) * 4
                a = pdata[si + 3]
                if a == 0:
                    continue
                di = (dy * fw + ox + x) * 4
                if a >= 250:
                    buf[di:di + 4] = pdata[si:si + 4]
                else:
                    ia = 255 - a
                    buf[di] = (pdata[si] * a + buf[di] * ia) >> 8
                    buf[di + 1] = (pdata[si + 1] * a + buf[di + 1] * ia) >> 8
                    buf[di + 2] = (pdata[si + 2] * a + buf[di + 2] * ia) >> 8
                    buf[di + 3] = 255
        return bytes(buf)

    t_start = time.monotonic()
    last_pad_send = 0.0

    try:
        while True:
            t0 = time.monotonic()
            key = window.pollKeys()
            if key < 0:
                stop_ev.set()
                return 'quit'
            focused = not bool(key & 0x40000)
            pressed = key & ~prev_key
            prev_key = key

            if pressed & 0x10000:
                with state_lock:
                    in_build = build['open']
                if in_build:
                    _trigger_build([65536])
                else:
                    if t0 - last_esc < 2.0:
                        stop_ev.set()
                        return 'left'
                    last_esc = t0
                    _toast(window, 'Press Esc again to leave room')

            with state_lock:
                in_build = build['open']
                b_img = build['img']
                cur_phase = state['phase']

            if connected_ev.is_set() and focused and not in_build and cur_phase in build_menus and (pressed & 128):
                _trigger_build([])
                in_build = True
            elif connected_ev.is_set() and focused and in_build:
                bkeys = [b for b in build_buttons if b != 65536 and (pressed & b)]
                if bkeys:
                    _trigger_build(bkeys)

            if cur_phase in build_menus and not was_in_build_menu:
                was_in_build_menu = True
                if not in_build:
                    _toast(window, 'Press V to open Status / Spec')
                last_frame_seq = -1
            elif cur_phase not in build_menus:
                was_in_build_menu = False
                if in_build:
                    with state_lock:
                        build['open'] = False
                        build['queue'].clear()
                    in_build = False

            if focused != prev_focused:
                prev_focused = focused
                if connected_ev.is_set():
                    send_text('ready' if focused else 'blur')

            if connected_ev.is_set() and focused and not in_build:
                for bit, tag in ((0x200, 'keyS'), (0x400, 'keyD'), (0x800, 'keyF')):
                    if pressed & bit:
                        send_text(tag)

            if pop_chat and connected_ev.is_set():
                try:
                    n = pop_chat(chat_buf, 256)
                    if n > 0:
                        txt = chat_buf.raw[:n].decode('utf-8', 'ignore').strip()
                        if txt:
                            send_text('chat:' + txt[:160])
                except Exception:
                    pass

            with state_lock:
                ep = state['epoch']
                act = state['active']
                ack = state['ack']
                phase = state['phase']
                sl = state['slot']
                raw = latest[0]
                sc = latest[1]
                fseq = latest[2]

            if ep != last_epoch:
                last_epoch = ep
                seq = 0
                eid = 0
                edges.clear()
                prev_held = 0

            held = (key & 0xff) if (focused and not in_build) else 0
            if connected_ev.is_set() and ep > 0 and act:
                diff = held ^ prev_held
                if diff:
                    for bit in BUTTONS:
                        if diff & bit:
                            eid = (eid + 1) & U32 or 1
                            edges.append((eid, bit, 1 if (held & bit) else 0))
                    prev_held = held
                if edges:
                    edges = [e for e in edges if newer(e[0], ack)][-8:]
                if diff or (t0 - last_pad_send >= 0.015):
                    last_pad_send = t0
                    seq = (seq + 1) & U32 or 1
                    stamp = int((t0 - t_start) * 1000) & U32
                    pkt = HEADER.pack(1, len(edges), held, ep, seq, stamp)
                    if edges:
                        pkt += b''.join(EDGE.pack(e, b, d, 0) for e, b, d in edges)
                    send_bytes(pkt)
            else:
                prev_held = held

            if in_build and b_img is not None:
                window.presentSized(b_img, 1)
                last_frame_seq = -1
            elif fseq != last_frame_seq and raw is not None:
                last_frame_seq = fseq
                shown_raw = _overlay_spec_pill(raw, sc) if (phase in build_menus and not in_build) else raw
                window.presentSized(shown_raw, sc)
            elif last_frame_seq == 0:
                window.presentSized(blank_buf, 1)

            b_hint = '   |   V status/spec' if (phase in build_menus and not in_build) else ''
            cap = f'RBO EX3 (Stream P{sl or "?"})   |   {phase}{b_hint}   |   T chat   |   Esc twice to leave'
            if cap != last_caption:
                last_caption = cap
                window.caption(cap.encode('utf-8', 'replace'))

            if error_box[0]:
                return error_box[0]
            if closed_ev.is_set():
                return 'Disconnected from room.'

            if not frame_ev.is_set():
                frame_ev.wait(0.004)
            frame_ev.clear()
    finally:
        stop_ev.set()
        lp = loop_box[0]
        ws = ws_box[0]
        if lp and ws and not ws.closed and not lp.is_closed():
            try:
                asyncio.run_coroutine_threadsafe(ws.close(), lp)
            except Exception:
                pass
        th.join(1.5)
