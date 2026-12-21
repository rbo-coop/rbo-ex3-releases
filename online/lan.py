import asyncio, ctypes as c, re, secrets, threading, time, json, unicodedata
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from aiohttp import web
from aiortc import RTCPeerConnection, RTCConfiguration, RTCIceServer, RTCIceTransportPolicy, RTCSessionDescription, MediaStreamTrack
import av
from online.protocol.pad import GuestPad
from online.players import Choice
from online.video import Video
from aiortc import RTCRtpSender, RTCRtpHeaderExtensionParameters
from aiortc.contrib.media import MediaRelay

_PLAYOUT_DELAY_URI = 'http://www.webrtc.org/experiments/rtp-hdrext/playout-delay'

def _install_playout_delay_ext():
    """Advertise and stamp WebRTC playout-delay (min=0ms, max=0ms) on video RTP packets.

    Tells Chrome/Edge/Safari VCMTiming to disable adaptive jitter buffering and
    A/V lip-sync video holdback so every decoded frame renders immediately.
    """
    try:
        from aiortc import codecs as acodecs, rtp
        if getattr(rtp.HeaderExtensionsMap, '_ex3_playout_delay', False):
            return
        v_exts = acodecs.HEADER_EXTENSIONS.get('video')
        if isinstance(v_exts, list) and not any(e.uri == _PLAYOUT_DELAY_URI for e in v_exts):
            used = {e.id for e in v_exts}
            ext_id = next((i for i in range(4, 15) if i not in used), None)
            if ext_id is not None:
                v_exts.append(RTCRtpHeaderExtensionParameters(id=ext_id, uri=_PLAYOUT_DELAY_URI))
        orig_cfg = rtp.HeaderExtensionsMap.configure
        orig_set = rtp.HeaderExtensionsMap.set
        def _cfg(self, parameters):
            orig_cfg(self, parameters)
            self._playout_delay_id = None
            for ext in parameters.headerExtensions:
                if ext.uri == _PLAYOUT_DELAY_URI:
                    self._playout_delay_id = ext.id
        def _set(self, values):
            prof, val = orig_set(self, values)
            pd_id = getattr(self, '_playout_delay_id', None)
            if pd_id:
                exts = list(rtp.unpack_header_extensions(prof, val)) if val else []
                exts.append((pd_id, b'\x00\x00\x00'))
                return rtp.pack_header_extensions(exts)
            return prof, val
        rtp.HeaderExtensionsMap.configure = _cfg
        rtp.HeaderExtensionsMap.set = _set
        rtp.HeaderExtensionsMap._ex3_playout_delay = True
    except Exception as e:
        print('WebRTC playout-delay ext setup skipped:', e, flush=True)

_install_playout_delay_ext()

class Audio(MediaStreamTrack):
    kind='audio'
    def __init__(self,lib):
        super().__init__()
        self.lib=lib
        self.start=None
        self.n=0

    async def recv(self):
        if self.start is None:
            self.start=time.monotonic()
            # Drain any stale audio buffered before the first guest subscribed.
            drain=av.AudioFrame(format='s16',layout='mono',samples=441)
            dp=c.c_void_p(drain.planes[0].buffer_ptr)
            for _ in range(32):
                if not self.lib.readPCM(dp):break
        elapsed=(time.monotonic()-self.start)*50
        if elapsed-self.n>2:self.n=int(elapsed)
        await asyncio.sleep(max(0,(self.n-elapsed)/50))
        f = av.AudioFrame(format='s16',layout='mono',samples=441)
        f.sample_rate = 22050
        p = c.c_void_p(f.planes[0].buffer_ptr)
        if not self.lib.readPCM(p):
            c.memset(p,0,882)
        if not getattr(self,'heard',False) and any(bytes(f.planes[0])[:882]):
            print('LAN nonzero PCM')
            self.heard=True
        f.time_base, f.pts = Fraction(1,22050), self.n*441
        self.n+=1
        return f

_turn_cache = (0.0, [], [])

def _load_cloudflare_turn():
    cfg = Path('online/turn.json')
    if not cfg.is_file():
        return None
    try:
        data = json.loads(cfg.read_text(encoding='utf-8'))
        key_id = str(data.get('key_id', '')).strip()
        api_token = str(data.get('api_token', '')).strip()
        if not key_id or not api_token or not re.fullmatch(r'[A-Za-z0-9_-]{8,128}', key_id):
            return None
        req = Request(
            f'https://rtc.live.cloudflare.com/v1/turn/keys/{key_id}/credentials/generate-ice-servers',
            data=b'{"ttl":3600}',
            headers={'Authorization': f'Bearer {api_token}', 'Content-Type': 'application/json', 'User-Agent': 'rbo-ex3/1.4'},
            method='POST',
        )
        with urlopen(req, timeout=8) as resp:
            res = json.loads(resp.read().decode('utf-8'))
        ice = res.get('iceServers')
        if isinstance(ice, dict):
            ice = [ice]
        return ice if isinstance(ice, list) else None
    except Exception as e:
        print('TURN credential fetch failed:', type(e).__name__, flush=True)
        return None

def _filter_turn_servers(raw):
    servers, clean = [], []
    for item in raw:
        if not isinstance(item, dict) or not item.get('urls'):
            continue
        urls = item['urls']
        if isinstance(urls, str):
            urls = [urls]
        if not isinstance(urls, list):
            continue
        # Only keep TURN relay URLs in online mode so STUN never exposes the host IP.
        urls = [u for u in urls if isinstance(u, str) and u.startswith(('turn:', 'turns:'))]
        if not urls:
            continue
        user = item.get('username')
        cred = item.get('credential')
        if (user is not None and not isinstance(user, str)) or (cred is not None and not isinstance(cred, str)):
            continue
        servers.append(RTCIceServer(urls=urls, username=user, credential=cred))
        entry = {'urls': urls}
        if user is not None: entry['username'] = user
        if cred is not None: entry['credential'] = cred
        clean.append(entry)
    return servers, clean

def ice_config(internet):
    global _turn_cache
    if not internet:
        return [], []
    now = time.monotonic()
    if _turn_cache[1] and now < _turn_cache[0]:
        return _turn_cache[1], _turn_cache[2]
    raw = _load_cloudflare_turn()
    if raw is None:
        cfg = Path('online/ice.json')
        if cfg.is_file():
            try:
                extra = json.loads(cfg.read_text(encoding='utf-8'))
                if isinstance(extra, list):
                    raw = extra
            except Exception:
                pass
    if not raw:
        return [], []
    servers, clean = _filter_turn_servers(raw)
    if servers:
        _turn_cache = (now + 2700, servers, clean)
    return servers, clean

def _strip_sdp_to_relay(sdp):
    lines = sdp.splitlines()
    kept = []
    relay_ips = set()
    for line in lines:
        if line.startswith('a=candidate:'):
            if ' typ relay' not in line:
                continue
            parts = line.split()
            if len(parts) >= 5:
                relay_ips.add(parts[4])
            line = re.sub(r'\braddr \S+ rport \d+', 'raddr 0.0.0.0 rport 0', line)
        kept.append(line)
    out = []
    for line in kept:
        if line.startswith('o='):
            line = re.sub(r'IN IP[46] \S+', 'IN IP4 0.0.0.0', line)
        elif line.startswith('c=IN IP4 '):
            ip = line[9:].split('/')[0].strip()
            if ip not in relay_ips:
                line = 'c=IN IP4 0.0.0.0'
        elif line.startswith('c=IN IP6 '):
            ip = line[9:].split('/')[0].strip()
            if ip not in relay_ips:
                line = 'c=IN IP4 0.0.0.0'
        out.append(line)
    return '\r\n'.join(out) + '\r\n', len(relay_ips)

class Seat:
    def __init__(self,room,slot):
        self.room,self.slot=room,slot
        self.choice=None
        self.notice=''
        self.session=None
        self.pc = None
        self.lock = threading.Lock()
        self.pad = GuestPad(1)
        self.pad.suspend()
        self.playing = self.focus = False
        self.epoch = 1
        self.flush = True
        self.shortcut=0
        self.pending_pong=None
        self.want_sd=False
        self.lobby_ready=False
        self.stats=(1,0,0)
        self.chat_times=[]
        self.pending_save=None
        self.pending_save_out=None
        self.save_seq=0

    def hotkey(self,msg):
        if not isinstance(msg,str) or msg not in ('keyS','keyD','keyF'):return False
        with self.lock:
            if self.focus and self.pad.active:self.shortcut=0x200<<'SDF'.index(msg[-1])
        return True

    def ping(self,msg):
        if not isinstance(msg,str) or not msg.startswith('ping:'):return False
        with self.lock:
            self.pending_pong=msg[5:24]
        return True

    def quality(self,msg):
        if not isinstance(msg,str) or msg not in ('qual:hd','qual:sd'):return False
        self.want_sd=(msg=='qual:sd')
        self.room.sync_quality()
        return True

    def ready_flag(self,msg):
        if not isinstance(msg,str) or msg not in ('ready:1','ready:0'):return False
        val=(msg=='ready:1')
        if val!=self.lobby_ready:
            self.lobby_ready=val
            self.room.bump_room()
        return True

    def chat(self,msg):
        if not isinstance(msg,str) or not msg.startswith('chat:'):return False
        now=time.monotonic()
        with self.lock:
            self.chat_times=[t for t in self.chat_times if now-t<10]
            if len(self.chat_times)>=5:return True
            self.chat_times.append(now)
        text=' '.join(msg[5:].split())[:160]
        if text:
            name=self.choice.name if self.choice else f'P{self.slot+1}'
            self.room.post_chat(self.slot+1,name,text)
        return True

    def reset(self):
        # Caller holds lock. Only the asyncio thread sends control messages.
        self.shortcut=0
        self.epoch += 1
        self.flush = True
        self.pad.suspend()
        if self.playing and self.focus:
            self.pad.resume(self.epoch)

    def sample(self,playing,guards):
        with self.lock:
            if playing != self.playing:
                self.playing = playing
                self.reset()
            was = self.pad.active
            bits = self.pad.sample(time.monotonic()*1000)
            if was and not self.pad.active:
                self.reset()
            if self.flush:
                guards[self.slot] = 0
                self.flush = False
            return bits

    async def status(self,pc,ch):
        last = None
        last_room = None
        chat_seen = max(0, self.room.chat_seq - 10)
        save_seen = 0
        while self.pc is pc:
            if ch.readyState=='open':
                with self.lock:
                    state = (self.epoch,self.pad.active,self.pad.ack,self.slot+1,
                             self.room.phase,self.notice)
                    pong = self.pending_pong
                    self.pending_pong = None
                    sseq = getattr(self, 'save_seq', 0)
                    sblob = getattr(self, 'pending_save_out', None) if sseq > save_seen else None
                if state!=last:
                    try:ch.send(json.dumps(state))
                    except Exception:break
                    last=state
                if pong is not None:
                    try:ch.send(json.dumps({'pong':pong}))
                    except Exception:break
                if sblob:
                    import base64 as _b64
                    try:ch.send(json.dumps({'save':_b64.b64encode(sblob).decode('ascii')}))
                    except Exception:break
                    save_seen = sseq
                snap = self.room.room_snapshot()
                if snap!=last_room:
                    try:ch.send(json.dumps({'room':snap}))
                    except Exception:break
                    last_room=snap
                for seq,slot,name,text in self.room.chat_since(chat_seen):
                    try:ch.send(json.dumps({'chat':[slot,name,text]}))
                    except Exception:break
                    chat_seen=seq
            await asyncio.sleep(.004)

    async def close(self,pc):
        if self.pc is pc:
            with self.room.roster:
                self.pc = None
                self.want_sd = False
                self.lobby_ready = False
                self.building = False
                if not self.room.locked:self.choice=None
            self.room.sync_quality()
            self.room.bump_room()
            with self.lock:
                self.focus=False
                self.reset()
        await pc.close()

    async def expire(self,pc):
        await asyncio.sleep(40)
        if self.pc is pc and pc.connectionState!='connected':
            await self.close(pc)

    async def offer(self,pc,ice_json=None,relay_only=False):
        self.session=secrets.token_hex(12)
        asyncio.create_task(self.expire(pc))
        for kind in ('video','audio'):
            track=self.room.video.subscribe() if kind=='video' else self.room.audio()
            transceiver=pc.addTransceiver(track,direction='sendonly')
            if kind=='video':
                track.sender=transceiver.sender
                caps=RTCRtpSender.getCapabilities(kind).codecs
                h264_caps=[]
                if self.room.video.has_h264():
                    h264_caps=[c for c in caps if c.mimeType.lower()=='video/h264' and c.parameters.get('packetization-mode')=='1']
                    h264_caps.sort(key=lambda c: 0 if c.parameters.get('profile-level-id','').lower()=='42e01f' else 1)
                vp8_caps=[c for c in caps if c.mimeType.lower()=='video/vp8']
                rtx_caps=[c for c in caps if c.mimeType.lower()=='video/rtx']
                transceiver.setCodecPreferences(h264_caps+vp8_caps+rtx_caps)
        ch=pc.createDataChannel('control')
        inp=pc.createDataChannel('input',ordered=False,maxRetransmits=0)
        @pc.on('connectionstatechange')
        async def changed():
            print('LAN peer',pc.connectionState,flush=True)
            if pc.connectionState in ('failed','closed') and self.pc is pc:
                await self.close(pc)
        @ch.on('close')
        def closed():
            if self.pc is pc:asyncio.create_task(self.close(pc))
        @ch.on('message')
        def control(msg):
            if self.pc is not pc or not isinstance(msg,str) or len(msg)>512:return
            if self.hotkey(msg) or self.chat(msg) or self.ping(msg) or self.quality(msg) or self.ready_flag(msg):return
            if msg=='leave':
                asyncio.create_task(self.close(pc))
            elif msg in ('ready','blur'):
                with self.lock:
                    self.focus=msg=='ready'
                    self.reset()
        @inp.on('message')
        def input_data(data):
            if self.pc is not pc or not isinstance(data,bytes) or len(data)>80:return
            with self.lock:
                if self.pad.active:
                    self.pad.receive(data,time.monotonic()*1000)
                    if not self.pad.active:self.reset()
        asyncio.create_task(self.status(pc,ch))
        try:
            await pc.setLocalDescription(await pc.createOffer())
        except Exception:
            await self.close(pc)
            raise
        sdp = pc.localDescription.sdp
        if relay_only:
            sdp, n_relay = _strip_sdp_to_relay(sdp)
            if n_relay == 0:
                await self.close(pc)
                return None
        payload = dict(session=self.session, sdp=sdp, ice=ice_json or [])
        if relay_only:
            payload['iceTransportPolicy'] = 'relay'
        return web.json_response(payload, headers={'Cache-Control':'no-store'})

class Room:
    internet=False
    origin=None
    def __init__(self,lib,ip,testing=False):
        self.testing=testing
        self.guest_root=None
        self.lib, self.ip = lib, ip
        self.token = secrets.token_urlsafe(18)
        self.pin = f'{secrets.randbelow(1000000):06d}'
        self.alias = None
        self.failures = []
        self.auth_failures = []
        self.select_times = []
        self.select_sem = None
        self.port = 8765
        self.ready=threading.Event()
        self.roster=threading.Lock()
        self.locked=False
        self.join_locked=False
        self.code=''
        self.room_name=''
        self.is_public=True
        self.has_password=False
        self.on_bump=None
        self.test_attacks=[0,0]
        self.phase='Opening'
        self.seats=[Seat(self,i) for i in (1,2)]
        self.video=Video(lib)
        self.relay=None
        self.chat_lock=threading.Lock()
        self.chat_seq=0
        self.chat_log=[]
        self.stage_name=''
        self.last_result=''
        self.host_info=('Host',2,1)
        self.editors=()
        self._last_hud=None

    def set_editors(self,editors):
        editors=tuple(editors)
        if editors!=self.editors:
            self.editors=editors
            self.bump_room()

    def kick(self,slot_index):
        if slot_index not in (0,1):return False
        seat=self.seats[slot_index]
        with self.roster:
            pc=seat.pc
            if not pc:return False
            seat.notice='Removed by host'
            if not self.locked:seat.choice=None
        loop=getattr(self,'loop',None)
        if loop and not loop.is_closed():
            asyncio.run_coroutine_threadsafe(seat.close(pc),loop)
        self.post_chat(0,'',f'P{slot_index+2} was removed')
        self.bump_room()
        return True

    def bump_room(self):
        cb=self.on_bump
        if cb:
            try:cb()
            except Exception:pass
        setter=getattr(self.lib,'setPartyStatus',None)
        if not setter:return
        if self.phase=='Playing':
            text=''
        else:
            parts=[]
            for s in self.seats:
                if s.pc and s.choice:
                    if (s.slot+1) in self.editors:st='Editing build'
                    elif s.lobby_ready:st='Ready'
                    else:st='Waiting'
                    parts.append(f'P{s.slot+1} {s.choice.name}: {st}')
            text='  ·  '.join(parts)
        if text!=self._last_hud:
            self._last_hud=text
            try:setter(text.encode('utf-8'))
            except Exception:pass

    def room_snapshot(self):
        hname,hjob,hlv=self.host_info
        party=[{'slot':1,'name':hname,'job':hjob,'lv':hlv,'status':'ready'}]
        for s in self.seats:
            slot_num=s.slot+1
            if s.choice and s.pc:
                lv,pts,sp=s.stats
                st='editing' if slot_num in self.editors else ('ready' if s.lobby_ready else 'waiting')
                party.append({'slot':slot_num,'name':s.choice.name,'job':s.choice.job,'lv':lv,'pts':pts,'sp':sp,'status':st})
            elif s.choice:
                party.append({'slot':slot_num,'name':s.choice.name,'job':s.choice.job,'lv':s.stats[0],'status':'disconnected'})
            else:
                party.append({'slot':slot_num,'name':None,'status':'open'})
        return {'phase':self.phase,'stage':self.stage_name,'result':self.last_result,'locked':self.locked,'party':party}

    def sync_quality(self):
        want_sd = any(s.pc and s.want_sd for s in self.seats)
        self.video.set_force_sd(want_sd)

    def post_chat(self,slot,name,text):
        clean=lambda s:''.join(ch for ch in str(s) if unicodedata.category(ch) not in ('Cc','Cf'))
        text=' '.join(clean(text).split())[:160]
        name=' '.join(clean(name).split())[:16]
        if not text:return
        with self.chat_lock:
            self.chat_seq+=1
            self.chat_log.append((self.chat_seq,slot,name,text))
            if len(self.chat_log)>30:self.chat_log=self.chat_log[-30:]
        push=getattr(self.lib,'pushChat',None)
        if push:
            try:
                line=f'★ {text}' if slot==0 else f'P{slot} {name}: {text}'
                push(line.encode('utf-8'))
            except Exception:pass

    def chat_since(self,seq):
        with self.chat_lock:
            if seq>=self.chat_seq:return ()
            return tuple(item for item in self.chat_log if item[0]>seq)

    def audio(self):
        if self.relay is None:
            self.relay=MediaRelay()
            self.source=Audio(self.lib)
        return self.relay.subscribe(self.source,buffered=False)

    def freeze(self):
        with self.roster:
            self.locked=True
            self.phase='Loading stage'
            self.last_result=''
            for s in self.seats:s.lobby_ready=False
            choices=[seat.choice for seat in self.seats]
        self.bump_room()
        return choices

    def thaw(self,phase='Stage map'):
        with self.roster:
            self.phase=phase
            self.locked=False
            if phase in ('Title','Waiting'):
                self.stage_name=''
                self.last_result=''
                self.editors=()
            for seat in self.seats:
                if seat.pc is None:
                    seat.choice=None
                    seat.building=False
                elif phase in ('Title','Waiting'):
                    seat.building=False
                    seat.lobby_ready=False
                elif seat.stats[1]>0 or seat.stats[2]>0:seat.lobby_ready=False
        self.bump_room()

    def inputs(self,playing,pads,party,guards,window):
        self.phase='Playing' if playing else 'Paused'
        for i,seat in enumerate(self.seats):
            bits=seat.sample(bool(playing and seat.choice and seat.pc),guards)
            if self.testing and bits&16:self.test_attacks[i]+=1
            if i<len(party):
                pads[i]=bits if seat.choice else (window.guestPad(2) if i==1 else 0)

    def finish(self,guards):
        self.phase='Stage results'
        for seat in self.seats:seat.sample(False,guards)

    async def signal(self,request):
        origins={f'http://{self.ip}:8765'}
        if self.alias:origins.add(f'http://{self.alias}:8765')
        if self.internet:
            if not self.origin:raise web.HTTPForbidden()
            origins={self.origin}
        if request.headers.get('Origin') not in origins or (self.testing and request.remote!=self.ip):
            raise web.HTTPForbidden()
        auth=request.headers.get('Authorization','').encode()
        if not secrets.compare_digest(auth,self.token.encode()):
            now=time.monotonic()
            if self.internet:
                self.auth_failures=[t for t in self.auth_failures if now-t<60]
                if len(self.auth_failures)>=10:
                    raise web.HTTPTooManyRequests(text='Too many attempts. Try again in one minute.')
                self.auth_failures.append(now)
                raise web.HTTPForbidden()
            self.failures=[t for t in self.failures if now-t<60]
            if len(self.failures)>=5:
                raise web.HTTPTooManyRequests(text='Too many attempts. Try again in one minute.')
            if not secrets.compare_digest(auth,self.pin.encode()):
                self.failures.append(now)
                raise web.HTTPForbidden()
        if request.path=='/build':return await self.builds.request(request)
        if request.path=='/switch':
            session=request.headers.get('Session','')
            body_text=await request.text()
            if len(body_text)>8192:raise web.HTTPRequestEntityTooLarge(8192,len(body_text))
            try:
                fields=json.loads(body_text)
                if not isinstance(fields,dict):raise ValueError()
                choice=Choice.parse(fields)
            except (TypeError,ValueError):
                raise web.HTTPBadRequest(text='Use 1–7 letters or digits and choose a class.')
            sw_save=None
            if isinstance(fields.get('save_b64'),str):
                import base64, binascii
                try:
                    raw_sv=base64.b64decode(fields['save_b64'].encode('ascii'),validate=True)
                except (binascii.Error,ValueError,UnicodeEncodeError):
                    raise web.HTTPBadRequest(text='Invalid save file encoding.')
                if len(raw_sv)!=0x66c:
                    raise web.HTTPBadRequest(text='Invalid save file size.')
                sw_save=raw_sv
            with self.roster:
                if self.locked:raise web.HTTPConflict(text='Cannot switch while a stage is running.')
                seat=next((s for s in self.seats if session and s.session and secrets.compare_digest(s.session,session) and s.pc),None)
                if not seat:raise web.HTTPConflict(text='Not connected.')
                seat.choice=choice
                seat.lobby_ready=False
                seat.notice='Switched'
                if sw_save is not None:seat.pending_save=sw_save
            self.post_chat(0,'',f'{choice.name} switched character')
            self.bump_room()
            return web.json_response({'ok':True},headers={'Cache-Control':'no-store'})
        if request.path=='/answer':
            session=request.headers.get('Session','')
            sdp_text=await request.text()
            if len(sdp_text)>16384:raise web.HTTPRequestEntityTooLarge(16384,len(sdp_text))
            seat=next((s for s in self.seats if session and s.session and secrets.compare_digest(s.session,session)),None)
            if not seat or not seat.pc or seat.pc.signalingState!='have-local-offer':
                raise web.HTTPConflict()
            pc=seat.pc
            try:
                await pc.setRemoteDescription(RTCSessionDescription(sdp=sdp_text,type='answer'))
            except Exception:
                await seat.close(pc)
                raise web.HTTPBadRequest()
            return web.Response(text='ok')
        body_text=await request.text()
        if len(body_text)>8192:raise web.HTTPRequestEntityTooLarge(8192,len(body_text))
        try:
            fields=json.loads(body_text)
            if not isinstance(fields,dict):raise ValueError()
            choice=Choice.parse(fields)
        except (TypeError,ValueError):
            raise web.HTTPBadRequest(text='Use 1–7 letters or digits and choose a class.')
        if request.path=='/select':
            now=time.monotonic()
            self.select_times=[t for t in self.select_times if now-t<10]
            if len(self.select_times)>=25:
                raise web.HTTPTooManyRequests(text='Slow down.')
            self.select_times.append(now)
            if self.select_sem is None:self.select_sem=asyncio.Semaphore(2)
            from online.select_ui import preview
            try:
                root=self.guest_root or Path('work/pre-party/empty')
                async with self.select_sem:
                    result=await asyncio.to_thread(preview,choice,fields,root)
            except (ValueError,TypeError,KeyError):raise web.HTTPBadRequest(text='Invalid character selection')
            return web.json_response(result,headers={'Cache-Control':'no-store'})
        upload_save=None
        if isinstance(fields.get('save_b64'),str):
            import base64, binascii
            try:
                raw_sv=base64.b64decode(fields['save_b64'].encode('ascii'),validate=True)
            except (binascii.Error,ValueError,UnicodeEncodeError):
                raise web.HTTPBadRequest(text='Invalid save file encoding.')
            if len(raw_sv)!=0x66c:
                raise web.HTTPBadRequest(text='Invalid save file size.')
            upload_save=raw_sv
        servers, ice_json = [], []
        use_ws = fields.get('transport')=='ws'
        if self.internet and not use_ws:
            servers, ice_json = await asyncio.to_thread(ice_config, True)
            if not servers:
                use_ws = True
        with self.roster:
            seat=next((s for s in self.seats if s.choice and s.choice.owner==choice.owner),None)
            if seat and self.locked and (seat.choice.job,seat.choice.slot)!=(choice.job,choice.slot):
                raise web.HTTPConflict(text='Rejoin with the same class and save slot until the next map.')
            if self.join_locked and not self.locked and not (seat and seat.pc):
                raise web.HTTPConflict(text='Room is locked.')
            if seat is None:
                if self.locked:
                    raise web.HTTPConflict(text='Stage in progress. Join at the next map.')
                if self.join_locked:
                    raise web.HTTPConflict(text='Room is locked.')
                seat=next((s for s in self.seats if not s.pc),None)
            if not seat:raise web.HTTPConflict(text='Both guest seats are taken.')
            previous=seat.pc
            resume=fields.get('resume')
            if previous and (not isinstance(resume,str) or not seat.session or not secrets.compare_digest(resume,seat.session)):
                raise web.HTTPConflict(text='Character already connected in another tab.')
            from online.internet import Remote
            want_codec='h264' if fields.get('codec')=='h264' else 'vp8'
            if use_ws:
                pc=Remote(codec=want_codec)
            elif self.internet:
                pc=RTCPeerConnection(RTCConfiguration(iceServers=servers,iceTransportPolicy=RTCIceTransportPolicy.RELAY))
            else:
                pc=RTCPeerConnection(RTCConfiguration(iceServers=[]))
            seat.pc=pc
            if not self.locked:
                seat.choice=choice
                seat.notice='Ready'
                seat.pending_save=upload_save
            with seat.lock:
                seat.focus=False
                seat.reset()
        if not previous:
            self.post_chat(0,'',f'{choice.name} joined!')
        self.bump_room()
        if previous:asyncio.create_task(previous.close())
        if not use_ws:
            resp = await seat.offer(pc, ice_json=ice_json, relay_only=self.internet)
            if resp is not None:
                return resp
            # TURN produced no relay candidates; fall back to Pinggy WebSocket relay so IP stays hidden.
            with self.roster:
                pc = Remote(codec=want_codec)
                seat.pc = pc
                if not self.locked:
                    seat.choice = choice
                    seat.notice = 'Ready'
        seat.session=secrets.token_hex(16)
        asyncio.create_task(seat.expire(pc))
        return web.json_response(dict(session=seat.session,ticket=pc.ticket),headers={'Cache-Control':'no-store'})

    async def serve(self):
        csp=("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
             "img-src 'self' data: blob:; connect-src 'self' ws: wss:; "
             "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
        sec_headers={
            'X-Content-Type-Options':'nosniff',
            'X-Frame-Options':'DENY',
            'Referrer-Policy':'no-referrer',
            'Cross-Origin-Opener-Policy':'same-origin',
            'Cross-Origin-Resource-Policy':'same-origin',
            'Permissions-Policy':'camera=(), microphone=(), geolocation=()',
            'Content-Security-Policy':csp,
        }
        @web.middleware
        async def security(request,handler):
            host=request.headers.get('Host','')
            allowed={f'{self.ip}:{self.port}'}
            if self.alias:allowed.add(f'{self.alias}:{self.port}')
            if self.internet and self.origin:
                netloc=urlparse(self.origin).netloc
                allowed.add(netloc)
                allowed.add(netloc+':443')
            if not host or host not in allowed:
                raise web.HTTPForbidden()
            resp=await handler(request)
            if isinstance(resp,web.StreamResponse):
                for k,v in sec_headers.items():
                    resp.headers.setdefault(k,v)
                resp.headers['Server']=''
            return resp
        app=web.Application(client_max_size=65536,middlewares=[security])
        root=Path('online/web')
        index=(root/'index.html').read_text()
        if self.internet:
            # A remote guest should not wait for three round trips of imports.
            import re
            bundle='\n'.join((root/(mod+'.mjs')).read_text() for mod in ('pad','keyboard','remote','join'))
            bundle=re.sub(r'^import .*?;$','',bundle,flags=re.M)
            index=re.sub(r'<script type="module" src="[^"]+"></script>',
                         lambda m:'<script type="module">'+bundle+'</script>',index)
        for name in ('index.html','pad.mjs' ,'keyboard.mjs','join.mjs','remote.mjs'):
            async def page(request,name=name):
                return web.Response(body=index.encode() if name=='index.html' else (root/name).read_bytes(),
                    content_type='text/html' if name.endswith('html') else 'text/javascript',
                    headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer'})
            app.router.add_get('/' if name=='index.html' else '/'+name,page)
        from online.internet import socket
        async def stream(request):return await socket(self,request)
        app.router.add_get('/stream',stream)
        app.router.add_get('/ping',lambda r:web.Response(text='ok',headers={'Cache-Control':'no-store'}))
        app.router.add_post('/build',self.signal)
        app.router.add_post('/select',self.signal)
        for route in ('/offer','/answer','/switch'):
            app.router.add_post(route,self.signal)
        runner=web.AppRunner(app,access_log=None)
        await runner.setup()
        await web.TCPSite(runner,self.ip,0 if self.internet else 8765).start()
        self.port=runner.addresses[0][1]
        self.loop=asyncio.get_running_loop()
        self.shutdown=asyncio.Event()
        self.ready.set()
        async def host_chat():
            pop=getattr(self.lib,'popChat',None)
            if not pop:return
            buf=c.create_string_buffer(256)
            while not self.shutdown.is_set():
                try:
                    n=pop(buf,256)
                    if n>0:
                        msg=buf.raw[:n].decode('utf-8','ignore').strip()
                        if msg:self.post_chat(1,'Host',msg)
                except Exception:pass
                await asyncio.sleep(.05)
        chat_task=asyncio.create_task(host_chat())
        await self.shutdown.wait()
        chat_task.cancel()
        if self.internet:
            await asyncio.gather(*(s.close(s.pc) for s in self.seats if s.pc),return_exceptions=True)
        await runner.cleanup()
        await asyncio.gather(*(s.close(s.pc) for s in self.seats if s.pc),return_exceptions=True)
        for view in list(self.video.views):view.stop()
        if self.video.worker:await self.video.worker

    def stop(self):
        if not self.ready.is_set():return
        if self.thread.is_alive() and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self.shutdown.set)
            self.thread.join(1.5)

    def start(self):
        self.thread=threading.Thread(target=asyncio.run,args=(self.serve(),),daemon=True)
        self.thread.start()
        if not self.ready.wait(5):raise RuntimeError('Cannot open LAN port 8765')
