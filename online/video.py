"""One capture clock and VP8 encoder. Each peer can lag at most two frames."""
import asyncio, ctypes, time, threading, sys
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import av
from aiortc import MediaStreamTrack
from aiortc.mediastreams import MediaStreamError

class Video:
    def __init__(self,lib):
        self.lib=lib
        self.serial=0
        self.last_scale=1
        self.origin=None
        self.pts=-1
        self.skipped=self.idle=0
        self.encoders={}
        self._h264_ok=None
        self.sources=None
        self.worker=None
        self.stop_pump=None
        self.views=set()
        self.number=0
        self.key=True
        self.force_sd=False

    def set_force_sd(self,enabled):
        enabled=bool(enabled)
        if enabled!=self.force_sd:
            self.force_sd=enabled
            self.key=True

    def has_h264(self):
        if self._h264_ok is None:
            enc=self._open_h264(640,480)
            self._h264_ok=enc is not None
        return self._h264_ok

    def _open_h264(self,w,h):
        br=6000000 if w==1280 else 2500000
        vbv=f'vbv-maxrate={br//1000}:vbv-bufsize={br//6000}'
        x264_opts={
            'preset':'ultrafast','tune':'zerolatency','profile':'baseline','threads':'2',
            'x264-params':f'sliced-threads=1:sync-lookahead=0:rc-lookahead=0:bframes=0:repeat-headers=1:{vbv}',
        }
        cands=[('libx264',x264_opts)]
        if sys.platform=='win32':
            cands.extend([
                ('h264_nvenc',{'preset':'p1','tune':'ull','zerolatency':'1','profile':'baseline'}),
                ('h264_qsv',{'preset':'veryfast','profile':'baseline'}),
                ('h264_amf',{'usage':'ultralowlatency','profile':'constrained_baseline'}),
            ])
        elif sys.platform=='darwin':
            cands.append(('h264_videotoolbox',{'realtime':'1','prio_speed':'1','profile':'baseline'}))
        for name,opts in cands:
            try:
                enc=av.CodecContext.create(name,'w')
                enc.width,enc.height=w,h
                enc.time_base=Fraction(1,90000)
                enc.framerate=Fraction(60,1)
                enc.pix_fmt='yuv420p'
                enc.bit_rate=br
                enc.max_b_frames=0
                enc.gop_size=120 if w==1280 else 90
                enc.options=opts
                enc.open()
                print(f'Video H.264 encoder: {name} {w}x{h} {br//1000}kbps',flush=True)
                return enc
            except Exception:
                continue
        return None

    def _open_vp8(self,w,h):
        enc=av.CodecContext.create('libvpx','w')
        enc.width,enc.height=w,h
        enc.time_base=Fraction(1,90000)
        enc.framerate=Fraction(60,1)
        enc.pix_fmt='yuv420p'
        enc.bit_rate=4000000 if w==1280 else 2000000
        enc.thread_count=4 if w==1280 else 2
        enc.gop_size=120 if w==1280 else 90
        enc.options={'deadline':'realtime','cpu-used':'16' if w==1280 else '12','lag-in-frames':'0',
                     'auto-alt-ref':'0','noise-sensitivity':'0','max-intra-rate':'300','error-resilient':'1'}
        enc.open()
        return enc

    def encode(self,frame,key,codecs):
        out={}
        for codec in codecs:
            enc=self.encoders.get(codec)
            need_key=key
            if enc is None or (frame.width,frame.height)!=(enc.width,enc.height):
                need_key=True
                enc=self._open_h264(frame.width,frame.height) if codec=='h264' else self._open_vp8(frame.width,frame.height)
                if enc is None:continue
                self.encoders[codec]=enc
            frame.pict_type=av.video.frame.PictureType.I if need_key else av.video.frame.PictureType.NONE
            try:
                pkts=enc.encode(frame)
                if pkts:out[codec]=pkts
            except Exception as e:
                print(f'Video encode error ({codec}): {e}',flush=True)
                self.encoders.pop(codec,None)
        return out

    def capture(self,key):
        # The native producer is already paced. Waiting a second time before
        # acquiring a surface can lose the next frame during a short catch-up.
        if self.sources is None:
            self.sources=[av.VideoFrame(640*s,480*s,'bgra') for s in (1,2)]
            self.buffers=[]
            for image in self.sources:
                plane=image.planes[0]
                assert plane.line_size==image.width*4
                self.buffers.append(ctypes.c_void_p(plane.buffer_ptr))
            self.lib.freshFrame.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint,ctypes.POINTER(ctypes.c_uint)]
            self.lib.freshFrame.restype=ctypes.c_uint
        scale=ctypes.c_uint(self.last_scale)
        want_sd=self.force_sd
        serial=self.lib.freshFrame(self.buffers[0],None if want_sd else self.buffers[1],self.serial,ctypes.byref(scale))
        if serial==0:
            time.sleep(0.004)
            return None
        sc=scale.value if scale.value in (1,2) else self.last_scale
        self.last_scale=sc
        f=self.sources[0 if (want_sd or sc==1) else 1]
        now=time.monotonic()
        self.captured=now
        if self.origin is None:self.origin=now
        if self.serial:
            self.skipped+=max(0,serial-self.serial-1)
            self.idle+=int(serial==self.serial)
        self.serial=serial
        frame=f.reformat(format='yuv420p')
        # Stamp true monotonic wall-clock PTS so RTP timestamps never drift
        # ahead of real time and inflate the browser's WebRTC jitter buffer.
        elapsed=round((now-self.origin)*90000)
        self.pts=max(self.pts+1,elapsed)
        frame.time_base,frame.pts=Fraction(1,90000),self.pts
        codecs={v.codec for v in list(self.views)} or {'vp8'}
        return self.encode(frame,key,codecs)

    def deliver(self,packets_by_codec):
        self.number+=1
        for view in list(self.views):
            pkts=packets_by_codec.get(view.codec)
            if pkts:
                for p in pkts:view.push(p)

    def pump(self,loop,stop):
        # Keep capture and encoding on one thread independent of audio and
        # aiortc's default executor. Only asyncio touches subscriber queues.
        if sys.platform=='darwin':
            # User-initiated work, like the game's sprite raster queue.
            ctypes.CDLL(None).pthread_set_qos_class_self_np(0x19,0)
        last=time.monotonic()
        while not stop.is_set():
            key,self.key=self.key,False
            started=time.monotonic()
            packet=self.capture(key)
            if not packet:
                self.key=self.key or key
                continue
            now=time.monotonic()
            if now-last>.025 and self.serial and self.idle==self.last_idle:
                print('Video gap/acquire/encode ms',self.serial,
                      [round(1000*x,2) for x in (now-last,self.captured-started,now-self.captured)])
            self.last_idle=self.idle
            last=now
            loop.call_soon_threadsafe(self.deliver,packet)

    async def produce(self):
        loop=asyncio.get_running_loop()
        self.last_idle=self.idle
        try:
            with ThreadPoolExecutor(max_workers=1,thread_name_prefix='EX3 video') as executor:
                while self.views:
                    self.stop_pump=threading.Event()
                    try:await loop.run_in_executor(executor,self.pump,loop,self.stop_pump)
                    finally:self.stop_pump.set()
        finally:
            self.worker=None
            for view in list(self.views):view.stop()

    def subscribe(self,codec='vp8'):
        return View(self,codec=codec)

class View(MediaStreamTrack):
    kind='video'
    def __init__(self,video,codec='vp8'):
        super().__init__()
        self.video=video
        self.codec='h264' if codec=='h264' else 'vp8'
        self.sender=None
        self.frames=asyncio.Queue(maxsize=2)
        self.needs_key=True

    def push(self,packet):
        if self.frames.full():
            # Inter-frame deltas depend on previous frames. Resume from a fresh key.
            while not self.frames.empty():self.frames.get_nowait()
            self.needs_key=True
        if self.needs_key and not packet.is_keyframe:
            self.video.key=True
            return
        self.needs_key=False
        self.frames.put_nowait(packet)

    async def recv(self):
        if self.readyState!='live':raise MediaStreamError
        hub=self.video
        if self.sender is not None:
            sc=getattr(self.sender,'_RTCRtpSender__codec',None)
            if sc is not None:
                want='h264' if 'h264' in sc.mimeType.lower() else 'vp8'
                if want!=self.codec:
                    self.codec=want
                    self.needs_key=True
                    hub.key=True
                    while not self.frames.empty():self.frames.get_nowait()
            if getattr(self.sender,'_RTCRtpSender__force_keyframe',False):
                try:self.sender._RTCRtpSender__force_keyframe=False
                except Exception:pass
                hub.key=True
        if self not in hub.views:
            hub.views.add(self)
            hub.key=True
            if hub.worker is None:hub.worker=asyncio.create_task(hub.produce())
        packet=await self.frames.get()
        if packet is None:raise MediaStreamError
        return packet

    def stop(self):
        if self.readyState=='live':
            self.video.views.discard(self)
            if not self.video.views and self.video.stop_pump:self.video.stop_pump.set()
            while not self.frames.empty():self.frames.get_nowait()
            self.frames.put_nowait(None)
        super().stop()
